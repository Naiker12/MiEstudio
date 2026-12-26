"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { motion } from "motion/react";
import { Check, Clapperboard, Heart, Pause, Play, Trash2 } from "lucide-react";

import { formatDuration, mediaUrl, type AssetItem } from "@/lib/api";
import { item as itemVariant } from "@/components/motion/presets";

export function VideoCard({
  clip,
  selected,
  onToggleSelect,
  onToggleFavorite,
  onRequestDelete,
}: {
  clip: AssetItem;
  selected: boolean;
  onToggleSelect: (id: string) => void;
  onToggleFavorite: (clip: AssetItem) => void;
  onRequestDelete?: (clip: AssetItem) => void;
}) {
  const [hovered, setHovered] = useState(false);
  const [progress, setProgress] = useState(0);
  const [playing, setPlaying] = useState(false);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const thumb = mediaUrl(clip.thumbUrl);
  const proxy = mediaUrl(clip.proxyUrl);

  useEffect(() => {
    const vid = videoRef.current;
    if (!vid) return;
    if (hovered && proxy) {
      vid.play().then(() => setPlaying(true)).catch(() => setPlaying(false));
    } else {
      vid.pause();
      vid.currentTime = 0;
    }
  }, [hovered, proxy]);

  return (
    <motion.div
      variants={itemVariant}
      className="group flex flex-col"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => {
        setHovered(false);
        setProgress(0);
        setPlaying(false);
      }}
    >
      <div
        className={`relative overflow-hidden rounded-card border-2 bg-surface transition-all duration-150 ${
          selected || hovered ? "border-ink shadow-sm" : "border-transparent"
        }`}
      >
        {/* B12: layoutId compartido para expandir suavemente a la vista de detalle */}
        <Link href={`/library/${clip.id}`} className="block focus:outline-none">
          <motion.div
            layoutId={`asset-media-${clip.id}`}
            className="relative aspect-[3/4] w-full overflow-hidden bg-surface"
          >
            {thumb ? (
              <img
                src={thumb}
                alt={clip.title}
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="grid h-full w-full place-items-center text-muted">
                <Clapperboard className="size-6 opacity-50" />
              </div>
            )}

            {/* B10: Vista previa silenciosa 480p al pasar el cursor */}
            {hovered && proxy && (
              <video
                ref={videoRef}
                src={proxy}
                muted
                playsInline
                loop
                preload="metadata"
                onTimeUpdate={(e) => {
                  const el = e.currentTarget;
                  if (el.duration > 0) setProgress(el.currentTime / el.duration);
                }}
                className="absolute inset-0 h-full w-full object-cover"
              />
            )}

            {/* Degradado inferior en hover para contraste de la barra */}
            {hovered && (
              <div className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-ink/70 to-transparent" />
            )}

            {/* Píldora de duración */}
            <span
              className={`absolute left-2.5 rounded-full bg-ink/80 px-2 py-0.5 font-mono text-[11px] font-medium text-cream backdrop-blur-sm transition-all ${
                hovered && proxy ? "bottom-9" : "bottom-2.5"
              }`}
            >
              {formatDuration(clip.duration)}
            </span>

            {/* Mini barra de progreso en hover (B10) */}
            {hovered && proxy && (
              <div className="absolute inset-x-2.5 bottom-2.5 flex items-center gap-2">
                <span className="grid size-5 shrink-0 place-items-center text-cream">
                  {playing ? (
                    <Pause className="size-3.5 fill-current" />
                  ) : (
                    <Play className="size-3.5 fill-current" />
                  )}
                </span>
                <div className="h-1 flex-1 overflow-hidden rounded-full bg-cream/35">
                  <div
                    className="h-full rounded-full bg-cream transition-all duration-100"
                    style={{ width: `${Math.round(progress * 100)}%` }}
                  />
                </div>
              </div>
            )}
          </motion.div>
        </Link>

        {/* Casilla de selección (B10) */}
        <button
          type="button"
          onClick={(e) => {
            e.preventDefault();
            e.stopPropagation();
            onToggleSelect(clip.id);
          }}
          aria-label={selected ? "Quitar selección" : "Seleccionar clip"}
          className={`absolute left-2.5 top-2.5 grid size-7 place-items-center rounded-lg transition-opacity duration-150 ${
            selected
              ? "bg-lime text-ink opacity-100 shadow"
              : hovered
                ? "bg-ink/85 text-cream opacity-100"
                : "bg-ink/60 text-cream opacity-0"
          }`}
        >
          <Check className={`size-4 ${selected ? "opacity-100" : "opacity-75"}`} strokeWidth={2.5} />
        </button>

        {/* Acciones rápidas arriba a la derecha: Favorito + Eliminar */}
        <div className="absolute right-2.5 top-2.5 flex items-center gap-1.5">
          {onRequestDelete && (
            <button
              type="button"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.preventDefault();
                e.stopPropagation();
                onRequestDelete(clip);
              }}
              aria-label={`Eliminar ${clip.title}`}
              title="Eliminar clip"
              className={`grid size-7 place-items-center rounded-lg bg-cream/92 text-ink shadow transition-all duration-150 hover:bg-pink hover:text-ink focus:opacity-100 ${
                hovered ? "opacity-100" : "opacity-0"
              }`}
            >
              <Trash2 className="size-3.5" />
            </button>
          )}
          <button
            type="button"
            onPointerDown={(e) => e.stopPropagation()}
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              onToggleFavorite(clip);
            }}
            aria-label={clip.isFavorite ? "Quitar de favoritos" : "Marcar como favorito"}
            className={`grid size-7 place-items-center rounded-lg bg-cream/92 text-ink shadow transition-opacity duration-150 focus:opacity-100 ${
              clip.isFavorite || hovered ? "opacity-100" : "opacity-0"
            }`}
          >
            <Heart
              className={`size-4 ${clip.isFavorite ? "fill-pink-strong text-pink-strong" : ""}`}
            />
          </button>
        </div>
      </div>

      <Link
        href={`/library/${clip.id}`}
        className="mt-2 truncate text-sm font-semibold text-ink hover:underline"
      >
        {clip.title}
      </Link>
      <div className="mt-1 flex flex-wrap gap-1.5">
        {clip.usedCount > 0 ? (
          <span className="rounded-full bg-lavender/45 px-2.5 py-0.5 text-[11px] font-medium text-ink">
            Usado en {clip.usedCount}
          </span>
        ) : (
          <span className="rounded-full bg-lime px-2.5 py-0.5 text-[11px] font-semibold text-ink">
            Sin usar
          </span>
        )}
      </div>
    </motion.div>
  );
}
