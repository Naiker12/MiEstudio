"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeft,
  Download,
  Folder,
  Loader2,
  Trash2,
} from "lucide-react";

import {
  exportCollectionZipUrl,
  fetchCollection,
  formatDuration,
  mediaUrl,
  removeCollectionItem,
} from "@/lib/api";

export function CollectionDetailView({ id }: { id: string }) {
  const queryClient = useQueryClient();
  const [downloading, setDownloading] = useState(false);

  const { data: collection, isLoading, isError } = useQuery({
    queryKey: ["collection", id],
    queryFn: () => fetchCollection(id),
  });

  const removeMutation = useMutation({
    mutationFn: (assetId: string) => removeCollectionItem(id, assetId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["collection", id] });
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      toast.success("Clip quitado de la colección.");
    },
  });

  if (isLoading) {
    return (
      <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" /> Cargando colección…
      </div>
    );
  }

  if (isError || !collection) {
    return (
      <div className="space-y-4 rounded-panel border border-pink-strong/60 bg-pink/30 p-8">
        <p className="font-semibold text-ink">No encontramos esta colección.</p>
        <Link
          href="/collections"
          className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm text-cream"
        >
          <ArrowLeft className="size-4" /> Volver a Colecciones
        </Link>
      </div>
    );
  }

  // B17: animación decorativa de archivos cayendo en una carpeta al descargar
  const handleDownloadAll = () => {
    setDownloading(true);
    window.location.href = exportCollectionZipUrl(collection.id);
    setTimeout(() => setDownloading(false), 950);
  };

  return (
    <div className="space-y-6">
      <AnimatePresence>
        {downloading && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="pointer-events-none fixed bottom-8 right-8 z-50 flex flex-col items-center rounded-2xl border border-border bg-cream p-5 shadow-2xl"
          >
            <div className="relative h-14 w-16">
              {[0, 1, 2].map((i) => (
                <motion.div
                  key={i}
                  initial={{ y: -28 - i * 10, opacity: 1, rotate: (i - 1) * 14 }}
                  animate={{ y: 18, opacity: 0, scale: 0.5 }}
                  transition={{ duration: 0.6, delay: i * 0.1 }}
                  className="absolute left-1/2 top-0 -ml-3 h-7 w-5 rounded bg-pink-strong"
                />
              ))}
              <Folder className="absolute bottom-0 left-1/2 size-10 -translate-x-1/2 fill-lime text-ink" />
            </div>
            <span className="mt-1 text-xs font-semibold text-ink">Empaquetando ZIP…</span>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <Link
            href="/collections"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-1.5 text-sm font-medium text-ink hover:bg-surface"
          >
            <ArrowLeft className="size-4" /> Volver a Colecciones
          </Link>
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-ink">
              {collection.name}
            </h1>
            <div className="mt-1.5 flex items-center gap-2.5 text-sm text-muted">
              <span className="rounded-full bg-lavender/50 px-2.5 py-0.5 text-xs font-semibold text-ink">
                {collection.itemsCount} {collection.itemsCount === 1 ? "clip" : "clips"}
              </span>
              <span>
                {collection.kind === "smart"
                  ? "Colección automática por etiqueta"
                  : "Colección personal"}
              </span>
            </div>
          </div>
        </div>

        {collection.itemsCount > 0 && (
          <button
            type="button"
            onClick={handleDownloadAll}
            className="inline-flex items-center gap-2 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
          >
            <Download className="size-4" />
            Descargar todo
          </button>
        )}
      </div>

      {collection.items.length === 0 ? (
        <div className="rounded-panel border border-dashed border-border bg-card p-10 text-center text-sm text-muted">
          Aún no hay clips aquí. Selecciona videos en{" "}
          <Link href="/library" className="font-semibold text-ink underline">
            Biblioteca
          </Link>{" "}
          y arrástralos a esta carpeta.
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {collection.items.map((clip, idx) => (
            <div key={clip.id} className="group space-y-2">
              <div className="relative aspect-[3/4] overflow-hidden rounded-card border-2 border-transparent bg-surface transition-colors group-hover:border-ink">
                <Link href={`/library/${clip.id}`} className="block h-full w-full">
                  {clip.thumbUrl && (
                    <img
                      src={mediaUrl(clip.thumbUrl) ?? undefined}
                      alt={clip.title}
                      className="h-full w-full object-cover"
                    />
                  )}
                </Link>
                <span className="absolute bottom-2 left-2 rounded-full bg-ink/80 px-2 py-0.5 font-mono text-[11px] text-cream">
                  {formatDuration(clip.duration)}
                </span>
                {collection.kind === "manual" && (
                  <button
                    type="button"
                    onClick={() => removeMutation.mutate(clip.id)}
                    aria-label="Quitar de colección"
                    className="absolute right-2 top-2 grid size-7 place-items-center rounded-full bg-cream/90 text-ink opacity-0 shadow transition-opacity group-hover:opacity-100"
                  >
                    <Trash2 className="size-3.5" />
                  </button>
                )}
              </div>
              <p className="truncate text-sm font-semibold text-ink">
                {String(idx + 1).padStart(2, "0")}. {clip.title}
              </p>
              <span
                className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-medium text-ink ${
                  clip.usedCount > 0 ? "bg-lavender/50" : "bg-lime"
                }`}
              >
                {clip.usedCount > 0 ? `Usado en ${clip.usedCount}` : "Sin usar"}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
