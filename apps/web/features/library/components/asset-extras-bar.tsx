"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { Download, FileText, Loader2, Scissors } from "lucide-react";

import { assetSubtitlesUrl, createShortClip, mediaUrl } from "@/lib/api";

interface AssetExtrasBarProps {
  assetId: string;
  duration: number;
  title: string;
  hasTranscript: boolean;
}

export function AssetExtrasBar({
  assetId,
  duration,
  title,
  hasTranscript,
}: AssetExtrasBarProps) {
  const maxEnd = Math.max(1, Math.round(duration || 10));
  const [startS, setStartS] = useState("0");
  const [endS, setEndS] = useState(String(Math.min(maxEnd, 15)));
  const [clipUrl, setClipUrl] = useState<string | null>(null);

  const clipMutation = useMutation({
    mutationFn: () =>
      createShortClip(assetId, {
        startS: Number(startS) || 0,
        endS: Number(endS) || Math.min(maxEnd, 15),
        title,
      }),
    onSuccess: (res) => {
      setClipUrl(mediaUrl(res.clipUrl));
      toast.success(res.message ?? "Clip corto listo.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo recortar el clip.");
    },
  });

  return (
    <section className="space-y-3 rounded-card border border-border bg-card p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-sm font-bold text-ink">
          <Scissors className="size-4" /> Subtítulos y clip corto
        </span>
        <div className="flex items-center gap-2">
          {hasTranscript ? (
            <>
              <a
                href={assetSubtitlesUrl(assetId, "srt")}
                className="inline-flex items-center gap-1 rounded-full border border-border bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface"
              >
                <FileText className="size-3.5" /> SRT
              </a>
              <a
                href={assetSubtitlesUrl(assetId, "vtt")}
                className="inline-flex items-center gap-1 rounded-full border border-border bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface"
              >
                <FileText className="size-3.5" /> VTT
              </a>
            </>
          ) : (
            <span className="text-[11px] text-muted">
              Reanaliza con transcripción para descargar SRT/VTT
            </span>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <label className="space-y-1 text-[11px] font-medium text-muted">
          Inicio (s)
          <input
            type="number"
            min={0}
            step={0.5}
            value={startS}
            onChange={(e) => setStartS(e.target.value)}
            className="block h-8 w-20 rounded-xl border border-border bg-cream px-2.5 text-xs text-ink focus:border-ink focus:outline-none"
          />
        </label>
        <label className="space-y-1 text-[11px] font-medium text-muted">
          Fin (s)
          <input
            type="number"
            min={0.5}
            step={0.5}
            value={endS}
            onChange={(e) => setEndS(e.target.value)}
            className="block h-8 w-20 rounded-xl border border-border bg-cream px-2.5 text-xs text-ink focus:border-ink focus:outline-none"
          />
        </label>
        <button
          type="button"
          disabled={clipMutation.isPending}
          onClick={() => clipMutation.mutate()}
          className="inline-flex h-8 items-center gap-1.5 rounded-full bg-ink px-4 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
        >
          {clipMutation.isPending ? (
            <Loader2 className="size-3.5 animate-spin" />
          ) : (
            <Scissors className="size-3.5" />
          )}
          Recortar clip
        </button>
        {clipUrl && (
          <a
            href={clipUrl}
            download="clip_corto.mp4"
            className="inline-flex h-8 items-center gap-1.5 rounded-full bg-lime px-4 text-xs font-semibold text-ink"
          >
            <Download className="size-3.5" /> Descargar MP4
          </a>
        )}
      </div>
    </section>
  );
}
