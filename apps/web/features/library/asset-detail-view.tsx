"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeft,
  Check,
  Clapperboard,
  Crosshair,
  Download,
  Loader2,
  Maximize2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  Volume2,
  VolumeX,
  X,
} from "lucide-react";

import {
  deleteAsset,
  fetchAsset,
  fetchSimilarAssets,
  formatDuration,
  mediaUrl,
  patchAsset,
  patchSceneFocus,
  reanalyzeAsset,
  restoreAsset,
  type AssetTag,
  type SceneItem,
} from "@/lib/api";
import { DeleteClipDialog } from "@/components/ui/delete-clip-dialog";
import { AssetExtrasBar } from "./components/asset-extras-bar";

const CATEGORIES: Array<{ key: string; label: string }> = [
  { key: "activity", label: "Actividad" },
  { key: "subject", label: "Sujeto" },
  { key: "place", label: "Lugar" },
  { key: "look", label: "Estilo" },
  { key: "shot", label: "Tipo de toma" },
  { key: "custom", label: "Etiquetas" },
];

export function AssetDetailView({ id }: { id: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  const [editingMeta, setEditingMeta] = useState(false);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftDesc, setDraftDesc] = useState("");
  const [addingCategory, setAddingCategory] = useState<string | null>(null);
  const [newTagName, setNewTagName] = useState("");
  const [selectedSceneId, setSelectedSceneId] = useState<number | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);

  const { data: asset, isLoading, isError } = useQuery({
    queryKey: ["asset", id],
    queryFn: () => fetchAsset(id),
  });

  const { data: similar } = useQuery({
    queryKey: ["asset-similar", id],
    queryFn: () => fetchSimilarAssets(id, 6),
    enabled: !!asset,
  });

  const updateMutation = useMutation({
    mutationFn: (payload: {
      title?: string;
      description?: string;
      tagItems?: Array<{ category: string; name: string }>;
    }) => patchAsset(id, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["asset", id], updated);
      void queryClient.invalidateQueries({ queryKey: ["assets"] });
      void queryClient.invalidateQueries({ queryKey: ["asset-similar", id] });
      toast.success("Cambios guardados.");
      setEditingMeta(false);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Error al guardar.");
    },
  });

  const focusMutation = useMutation({
    mutationFn: ({ sceneId, fx, fy }: { sceneId: number; fx: number; fy: number }) =>
      patchSceneFocus(id, sceneId, fx, fy),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["asset", id] });
      toast.success("Punto de enfoque guardado para futuros carruseles.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo guardar el enfoque.");
    },
  });

  const reanalyzeMutation = useMutation({
    mutationFn: () => reanalyzeAsset(id),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["asset", id] });
      void queryClient.invalidateQueries({ queryKey: ["assets"] });
      toast.success(res.message ?? "Reanalizando clip…");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo reanalizar este clip.");
    },
  });

  const trashMutation = useMutation({
    mutationFn: ({ permanent }: { permanent: boolean }) => deleteAsset(id, permanent),
    onSuccess: (res, vars) => {
      setDeleteDialogOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["assets"] });
      void queryClient.invalidateQueries({ queryKey: ["duplicates"] });
      void queryClient.invalidateQueries({ queryKey: ["trash"] });
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      void queryClient.invalidateQueries({ queryKey: ["inicio-assets-count"] });
      if (vars.permanent) {
        toast.success(res.message ?? "Clip eliminado definitivamente.");
      } else {
        toast.success(res.message ?? "Clip movido a la papelera.", {
          action: {
            label: "Deshacer",
            onClick: () => {
              void restoreAsset(id)
                .then(() => {
                  void queryClient.invalidateQueries({ queryKey: ["assets"] });
                  void queryClient.invalidateQueries({ queryKey: ["duplicates"] });
                  void queryClient.invalidateQueries({ queryKey: ["trash"] });
                  toast.success("Clip restaurado en tu biblioteca.");
                })
                .catch(() => {
                  toast.error("No se pudo restaurar el clip.");
                });
            },
          },
        });
      }
      router.push("/library");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo eliminar el clip.");
    },
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" /> Cargando clip…
      </div>
    );
  }

  if (isError || !asset) {
    return (
      <div className="space-y-4 rounded-panel border border-pink-strong/60 bg-pink/30 p-8">
        <p className="text-base font-semibold text-ink">No encontramos este clip.</p>
        <Link
          href="/library"
          className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm font-medium text-cream"
        >
          <ArrowLeft className="size-4" /> Volver a Biblioteca
        </Link>
      </div>
    );
  }

  const videoSrc = mediaUrl(asset.proxyUrl ?? asset.originalUrl);
  const downloadHref = mediaUrl(asset.originalUrl ?? asset.proxyUrl);
  const effectiveDuration = duration || asset.duration || 0;
  const activeScene: SceneItem | null =
    asset.scenes && asset.scenes.length > 0
      ? (asset.scenes.find((sc) => sc.id === selectedSceneId) ?? asset.scenes[0])
      : null;

  const groupedTags = (cat: string): AssetTag[] =>
    asset.tags.filter((t) =>
      cat === "custom"
        ? !["activity", "subject", "place", "look", "shot"].includes(t.category)
        : t.category === cat,
    );

  const handleRemoveTag = (target: AssetTag) => {
    const next = asset.tags
      .filter((t) => !(t.category === target.category && t.name === target.name))
      .map((t) => ({ category: t.category, name: t.name }));
    updateMutation.mutate({ tagItems: next });
  };

  const handleAddTag = (category: string) => {
    const name = newTagName.trim();
    if (!name) return;
    const next = [
      ...asset.tags.map((t) => ({ category: t.category, name: t.name })),
      { category, name },
    ];
    updateMutation.mutate({ tagItems: next });
    setNewTagName("");
    setAddingCategory(null);
  };

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      void v.play();
      setIsPlaying(true);
    } else {
      v.pause();
      setIsPlaying(false);
    }
  };

  const seekTo = (secs: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = secs;
    setCurrentTime(secs);
  };

  return (
    <div className="space-y-6">
      {/* Barra superior */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          href="/library"
          className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-surface"
        >
          <ArrowLeft className="size-4" />
          Volver a Biblioteca
        </Link>

        <div className="flex flex-wrap items-center gap-2.5">
          <span className="rounded-full bg-surface px-3 py-1.5 text-xs font-medium text-ink">
            Usado en {asset.usedCount} {asset.usedCount === 1 ? "carrusel" : "carruseles"}
          </span>
          <button
            type="button"
            disabled={reanalyzeMutation.isPending}
            onClick={() => reanalyzeMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-surface disabled:opacity-60"
          >
            <RefreshCw
              className={`size-4 ${reanalyzeMutation.isPending ? "animate-spin" : ""}`}
            />
            {reanalyzeMutation.isPending ? "Reanalizando…" : "Reanalizar"}
          </button>
          <button
            type="button"
            disabled={trashMutation.isPending}
            onClick={() => setDeleteDialogOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-full border border-pink-strong/45 bg-card px-3.5 py-2 text-sm font-medium text-ink hover:bg-pink/40 disabled:opacity-60"
          >
            <Trash2 className="size-4" />
            Eliminar
          </button>
          <button
            type="button"
            onClick={() =>
              toast.info("Las colecciones se activan en la Etapa 5.")
            }
            className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-surface"
          >
            <Plus className="size-4" />
            Añadir a colección
          </button>
          {downloadHref && (
            <a
              href={downloadHref}
              download={asset.originalName}
              className="inline-flex items-center gap-1.5 rounded-full bg-lime px-5 py-2 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
            >
              <Download className="size-4" />
              Descargar
            </a>
          )}
        </div>
      </div>

      {/* Layout principal fiel a la maqueta de Detalle */}
      <div className="grid gap-8 lg:grid-cols-[minmax(300px,420px)_1fr]">
        {/* Reproductor izquierdo + escenas */}
        <div className="space-y-4">
          <motion.div
            layoutId={`asset-media-${asset.id}`}
            className="relative aspect-[9/14] w-full overflow-hidden rounded-panel bg-ink shadow-md"
          >
            {videoSrc ? (
              <video
                ref={videoRef}
                src={videoSrc}
                poster={mediaUrl(asset.thumbUrl) ?? undefined}
                playsInline
                muted={isMuted}
                onClick={togglePlay}
                onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
                onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                onPlay={() => setIsPlaying(true)}
                onPause={() => setIsPlaying(false)}
                className="h-full w-full cursor-pointer object-cover"
              />
            ) : (
              <div className="grid h-full w-full place-items-center text-cream/40">
                <Clapperboard className="size-10" />
              </div>
            )}

            {!isPlaying && (
              <button
                type="button"
                onClick={togglePlay}
                aria-label="Reproducir"
                className="absolute left-1/2 top-1/2 grid size-16 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-cream/90 text-ink shadow-lg transition-transform hover:scale-105"
              >
                <Play className="ml-1 size-7 fill-current" />
              </button>
            )}

            {/* Controles inferiores con barra rosa */}
            <div className="absolute inset-x-0 bottom-0 space-y-2.5 bg-gradient-to-t from-ink/90 via-ink/55 to-transparent p-4">
              <input
                type="range"
                min={0}
                max={effectiveDuration || 1}
                step={0.05}
                value={Math.min(currentTime, effectiveDuration || 1)}
                onChange={(e) => seekTo(Number(e.target.value))}
                className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-cream/35 accent-[#f2c1ea]"
              />
              <div className="flex items-center justify-between text-xs text-cream">
                <div className="flex items-center gap-3">
                  <button type="button" onClick={togglePlay} aria-label="Reproducir o pausar">
                    {isPlaying ? <Pause className="size-4 fill-current" /> : <Play className="size-4 fill-current" />}
                  </button>
                  <span className="font-mono">
                    {formatDuration(currentTime)} / {formatDuration(effectiveDuration)}
                  </span>
                </div>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={() => setIsMuted((m) => !m)}
                    aria-label="Silenciar"
                  >
                    {isMuted ? <VolumeX className="size-4" /> : <Volume2 className="size-4" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => void videoRef.current?.requestFullscreen?.()}
                    aria-label="Pantalla completa"
                  >
                    <Maximize2 className="size-4" />
                  </button>
                </div>
              </div>
            </div>
          </motion.div>

          {/* Escenas detectadas + puntaje de calidad + punto de enfoque */}
          {asset.scenes && asset.scenes.length > 0 && activeScene && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold tracking-wide text-muted uppercase">
                  Escenas ({asset.scenes.length})
                </p>
                {asset.bestQualityScore != null && (
                  <span className="rounded-full bg-lime-soft px-2.5 py-0.5 text-[11px] font-semibold text-ink">
                    Mejor toma: {Math.round(asset.bestQualityScore)}/100
                  </span>
                )}
              </div>
              <div className="flex gap-2.5 overflow-x-auto pb-1">
                {asset.scenes.map((scene) => (
                  <button
                    key={scene.id}
                    type="button"
                    onClick={() => {
                      setSelectedSceneId(scene.id);
                      seekTo(scene.startS);
                    }}
                    className={`group shrink-0 overflow-hidden rounded-xl border bg-card text-left transition-colors ${
                      activeScene.id === scene.id
                        ? "border-ink ring-2 ring-lime"
                        : "border-border hover:border-ink"
                    }`}
                  >
                    <div className="relative h-14 w-24 bg-surface">
                      {scene.thumbUrl && (
                        <img
                          src={mediaUrl(scene.thumbUrl) ?? undefined}
                          alt={`Escena ${scene.sceneIndex + 1}`}
                          className="h-full w-full object-cover"
                        />
                      )}
                      <span className="absolute bottom-1 left-1 rounded bg-ink/80 px-1.5 py-0.5 font-mono text-[10px] text-cream">
                        {formatDuration(scene.startS)}
                      </span>
                      {scene.qualityScore != null && (
                        <span className="absolute right-1 top-1 rounded bg-cream/90 px-1 py-0.5 font-mono text-[9px] font-bold text-ink">
                          {Math.round(scene.qualityScore)}
                        </span>
                      )}
                    </div>
                  </button>
                ))}
              </div>
              {activeScene.thumbUrl && (
                <div className="rounded-2xl border border-border bg-card p-3">
                  <div className="mb-2 flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
                      <Crosshair className="size-3.5" /> Punto de enfoque (escena {activeScene.sceneIndex + 1})
                    </span>
                    <span className="font-mono text-[10px] text-muted">
                      {Math.round((activeScene.focusX ?? 0.5) * 100)}% · {Math.round((activeScene.focusY ?? 0.5) * 100)}%
                    </span>
                  </div>
                  <button
                    type="button"
                    disabled={focusMutation.isPending}
                    onClick={(e) => {
                      const rect = e.currentTarget.getBoundingClientRect();
                      const fx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
                      const fy = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
                      focusMutation.mutate({
                        sceneId: activeScene.id,
                        fx: Number(fx.toFixed(3)),
                        fy: Number(fy.toFixed(3)),
                      });
                    }}
                    className="relative block h-28 w-full cursor-crosshair overflow-hidden rounded-xl border border-border bg-surface"
                  >
                    <img
                      src={mediaUrl(activeScene.thumbUrl) ?? undefined}
                      alt="Elegir punto de enfoque"
                      className="h-full w-full object-cover"
                    />
                    <span
                      aria-hidden
                      className="pointer-events-none absolute size-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-cream bg-lime shadow ring-2 ring-ink"
                      style={{
                        left: `${(activeScene.focusX ?? 0.5) * 100}%`,
                        top: `${(activeScene.focusY ?? 0.5) * 100}%`,
                      }}
                    />
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Columna derecha: título editable + tarjeta rosa + parecidos */}
        <div className="space-y-6">
          <div>
            {editingMeta ? (
              <div className="space-y-3 rounded-card border border-border bg-card p-4">
                <input
                  value={draftTitle}
                  onChange={(e) => setDraftTitle(e.target.value)}
                  className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-xl font-bold text-ink focus:border-ink focus:outline-none"
                />
                <textarea
                  value={draftDesc}
                  onChange={(e) => setDraftDesc(e.target.value)}
                  rows={2}
                  className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm text-ink focus:border-ink focus:outline-none"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setEditingMeta(false)}
                    className="rounded-full border border-border px-4 py-1.5 text-xs font-medium text-ink"
                  >
                    Cancelar
                  </button>
                  <button
                    type="button"
                    disabled={updateMutation.isPending}
                    onClick={() =>
                      updateMutation.mutate({ title: draftTitle, description: draftDesc })
                    }
                    className="inline-flex items-center gap-1.5 rounded-full bg-lime px-4 py-1.5 text-xs font-semibold text-ink"
                  >
                    <Check className="size-3.5" /> Guardar
                  </button>
                </div>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setDraftTitle(asset.title);
                  setDraftDesc(asset.description);
                  setEditingMeta(true);
                }}
                className="group block text-left"
                title="Haz clic para editar título y descripción"
              >
                <h1 className="text-3xl font-bold tracking-tight text-ink group-hover:underline">
                  {asset.title}
                </h1>
                <p className="mt-2 max-w-2xl text-base text-ink/75">
                  {asset.description || "Haz clic para añadir una descripción que mejore la búsqueda."}
                </p>
              </button>
            )}
          </div>

          {/* Tarjeta rosa: "Qué hay en este clip" */}
          <section className="rounded-panel bg-pink p-6">
            <h2 className="text-lg font-bold text-ink">Qué hay en este clip</h2>

            <div className="mt-4 divide-y divide-pink-strong/40">
              {CATEGORIES.map(({ key, label }) => {
                const items = groupedTags(key);
                const isCustom = key === "custom";
                return (
                  <div
                    key={key}
                    className="grid items-center gap-2 py-3 sm:grid-cols-[120px_1fr]"
                  >
                    <span className="text-sm font-medium text-ink/75">{label}</span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {items.map((tag) => (
                        <span
                          key={`${tag.category}-${tag.name}`}
                          className={`inline-flex items-center gap-1 rounded-full px-3 py-1 text-xs font-medium text-ink ${
                            isCustom ? "bg-lavender/75" : "bg-cream/90"
                          }`}
                        >
                          {tag.name}
                          <button
                            type="button"
                            onClick={() => handleRemoveTag(tag)}
                            aria-label={`Quitar ${tag.name}`}
                            className="opacity-60 hover:opacity-100"
                          >
                            <X className="size-3" />
                          </button>
                        </span>
                      ))}

                      {addingCategory === key ? (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            handleAddTag(key);
                          }}
                          className="inline-flex items-center gap-1"
                        >
                          <input
                            autoFocus
                            value={newTagName}
                            onChange={(e) => setNewTagName(e.target.value)}
                            onBlur={() => {
                              if (!newTagName.trim()) setAddingCategory(null);
                            }}
                            placeholder="Nueva etiqueta"
                            className="w-28 rounded-full border border-ink/25 bg-cream px-2.5 py-0.5 text-xs text-ink focus:outline-none"
                          />
                          <button
                            type="submit"
                            className="grid size-6 place-items-center rounded-full bg-ink text-cream"
                          >
                            <Check className="size-3" />
                          </button>
                        </form>
                      ) : (
                        <button
                          type="button"
                          onClick={() => {
                            setAddingCategory(key);
                            setNewTagName("");
                          }}
                          aria-label={`Añadir a ${label}`}
                          className="grid size-6 place-items-center rounded-full bg-pink-strong/80 text-ink transition-transform hover:scale-105"
                        >
                          <Plus className="size-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <AssetExtrasBar
            assetId={asset.id}
            duration={effectiveDuration}
            title={asset.title}
            hasTranscript={Boolean(asset.scenes?.some((sc) => sc.transcript && sc.transcript.trim()))}
          />

          {/* Parecidos */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold text-ink">Parecidos</h2>
            {!similar || similar.items.length === 0 ? (
              <p className="text-sm text-muted">
                Importa más clips para ver sugerencias similares.
              </p>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-6">
                {similar.items.map((item) => (
                  <Link
                    key={item.id}
                    href={`/library/${item.id}`}
                    className="group space-y-1.5"
                  >
                    <div className="relative aspect-[3/4] overflow-hidden rounded-xl border border-transparent bg-surface transition-colors group-hover:border-ink">
                      {item.thumbUrl ? (
                        <img
                          src={mediaUrl(item.thumbUrl) ?? undefined}
                          alt={item.title}
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        <div className="grid h-full w-full place-items-center text-muted">
                          <Clapperboard className="size-4 opacity-50" />
                        </div>
                      )}
                      <span className="absolute bottom-1.5 left-1.5 rounded-full bg-ink/80 px-2 py-0.5 font-mono text-[10px] text-cream">
                        {formatDuration(item.duration)}
                      </span>
                    </div>
                    <p className="line-clamp-2 text-xs font-medium text-ink">
                      {item.title}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
      <DeleteClipDialog
        open={deleteDialogOpen}
        clips={[
          {
            id: asset.id,
            title: asset.title,
            size: asset.size,
            thumbUrl: asset.thumbUrl,
            usedCount: asset.usedCount,
          },
        ]}
        mode="trash"
        isPending={trashMutation.isPending}
        onOpenChange={setDeleteDialogOpen}
        onConfirm={(opts) => trashMutation.mutate(opts)}
      />
    </div>
  );
}
