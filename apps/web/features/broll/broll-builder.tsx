"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { Clapperboard, Download, Film, Loader2, Sparkles } from "lucide-react";

import {
  matchBrollScript,
  mediaUrl,
  renderBrollVideo,
  type BrollMatchItem,
} from "@/lib/api";

export function BrollBuilder() {
  const [script, setScript] = useState("");
  const [matches, setMatches] = useState<BrollMatchItem[]>([]);
  const [renderedUrl, setRenderedUrl] = useState<string | null>(null);

  const matchMutation = useMutation({
    mutationFn: () => matchBrollScript(script.trim()),
    onSuccess: (res) => {
      setMatches(res.items);
      setRenderedUrl(null);
      toast.success(res.message ?? "Sugerencias listas.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudieron sugerir clips.");
    },
  });

  const renderMutation = useMutation({
    mutationFn: () =>
      renderBrollVideo(
        matches
          .filter((m) => m.match)
          .map((m) => ({
            assetId: m.match!.assetId,
            startS: m.match!.startS,
            endS: m.match!.endS,
          })),
      ),
    onSuccess: (res) => {
      setRenderedUrl(mediaUrl(res.videoUrl));
      toast.success(res.message ?? "Video B-roll listo para descargar.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo armar el video.");
    },
  });

  const usableCount = matches.filter((m) => m.match).length;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="grid size-11 place-items-center rounded-2xl bg-pink text-ink">
            <Clapperboard className="size-5" />
          </span>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink">Armador de B-roll</h1>
            <p className="text-sm text-muted">
              Pega tu guion y sugerimos un clip de tu biblioteca para cada frase.
            </p>
          </div>
        </div>
      </header>

      <section className="space-y-3 rounded-panel border border-border bg-card p-5">
        <textarea
          value={script}
          onChange={(e) => setScript(e.target.value)}
          rows={5}
          placeholder={
            "Empiezo la mañana preparando café.\nReviso mis pendientes en el portátil.\nTermino grabando ideas en el balcón."
          }
          className="w-full rounded-2xl border border-border bg-cream p-4 text-sm text-ink placeholder:text-muted/75 focus:border-ink focus:outline-none"
        />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-muted">
            Separa cada idea con punto o salto de línea (máximo 24 frases).
          </p>
          <button
            type="button"
            disabled={matchMutation.isPending || script.trim().length < 3}
            onClick={() => matchMutation.mutate()}
            className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-semibold text-cream hover:opacity-90 disabled:opacity-50"
          >
            {matchMutation.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Sparkles className="size-4" />
            )}
            Sugerir clips
          </button>
        </div>
      </section>

      {matches.length > 0 && (
        <section className="space-y-4 rounded-panel border border-border bg-card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-bold text-ink">
              Storyboard sugerido ({matches.length} frases)
            </h2>
            <div className="flex items-center gap-2">
              {renderedUrl && (
                <a
                  href={renderedUrl}
                  download="miestudio_broll.mp4"
                  className="inline-flex items-center gap-1.5 rounded-full bg-lime px-4 py-2 text-xs font-semibold text-ink"
                >
                  <Download className="size-3.5" /> Descargar MP4
                </a>
              )}
              <button
                type="button"
                disabled={renderMutation.isPending || usableCount === 0}
                onClick={() => renderMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
              >
                {renderMutation.isPending ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Film className="size-3.5" />
                )}
                {renderMutation.isPending ? "Armando video…" : "Exportar video B-roll"}
              </button>
            </div>
          </div>

          <div className="space-y-3">
            {matches.map((item) => (
              <div
                key={`${item.index}-${item.line}`}
                className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-border bg-cream p-3.5"
              >
                <div className="min-w-[200px] flex-1 space-y-1">
                  <span className="font-mono text-[10px] font-bold text-muted uppercase">
                    Frase {item.index + 1}
                  </span>
                  <p className="text-sm font-medium text-ink">{item.line}</p>
                </div>

                {item.match ? (
                  <Link
                    href={`/library/${item.match.assetId}`}
                    className="flex items-center gap-3 rounded-xl border border-border bg-card p-2 pr-3 hover:border-ink"
                  >
                    <div className="h-14 w-12 overflow-hidden rounded-lg bg-surface">
                      {item.match.thumbUrl && (
                        <img
                          src={mediaUrl(item.match.thumbUrl) ?? undefined}
                          alt={item.match.title}
                          className="h-full w-full object-cover"
                        />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="max-w-[180px] truncate text-xs font-bold text-ink">
                        {item.match.title}
                      </p>
                      <p className="font-mono text-[10px] text-muted">
                        {item.match.startS.toFixed(1)}s – {item.match.endS.toFixed(1)}s
                      </p>
                    </div>
                  </Link>
                ) : (
                  <span className="rounded-full bg-surface px-3 py-1 text-xs text-muted">
                    Sin clips en tu biblioteca
                  </span>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
