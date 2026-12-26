"use client";

import { useState } from "react";
import { AlertTriangle, Clapperboard, Loader2, Trash2 } from "lucide-react";

import { formatBytes, mediaUrl } from "@/lib/api";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export interface DeleteClipTarget {
  id: string;
  title: string;
  size: number;
  thumbUrl: string | null;
  usedCount?: number;
}

export function DeleteClipDialog({
  open,
  clips,
  mode = "trash",
  isPending = false,
  onOpenChange,
  onConfirm,
}: {
  open: boolean;
  clips: DeleteClipTarget[];
  mode?: "trash" | "permanent";
  isPending?: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: (options: { permanent: boolean }) => void;
}) {
  const [permanentChecked, setPermanentChecked] = useState(false);

  const count = clips.length;
  const totalBytes = clips.reduce((acc, c) => acc + (c.size || 0), 0);
  const usedTotal = clips.reduce((acc, c) => acc + (c.usedCount ?? 0), 0);
  const isPermanent = mode === "permanent" || permanentChecked;
  const previewClips = clips.slice(0, 4);

  const handleOpenChange = (next: boolean) => {
    if (!next) {
      setPermanentChecked(false);
    }
    onOpenChange(next);
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (!isPending ? handleOpenChange(next) : undefined)}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2.5">
            <span
              className={`grid size-9 shrink-0 place-items-center rounded-xl ${
                isPermanent
                  ? "bg-pink-strong/35 text-ink"
                  : "bg-pink/60 text-ink"
              }`}
            >
              {isPermanent ? (
                <AlertTriangle className="size-4.5" />
              ) : (
                <Trash2 className="size-4.5" />
              )}
            </span>
            <span>
              {isPermanent
                ? count === 1
                  ? "¿Eliminar clip definitivamente?"
                  : `¿Eliminar ${count} clips definitivamente?`
                : count === 1
                  ? "¿Mover clip a la papelera?"
                  : `¿Mover ${count} clips a la papelera?`}
            </span>
          </DialogTitle>
          <DialogDescription>
            {isPermanent
              ? "Esta acción no se puede deshacer. Se borrarán de la biblioteca y del índice de búsqueda (los archivos compartidos por otro clip se conservan)."
              : "Podrás restaurarlo cuando quieras desde Duplicados → Papelera."}
          </DialogDescription>
        </DialogHeader>

        {/* Vista previa de los clips afectados */}
        {count > 0 && (
          <div className="flex items-center gap-3 rounded-card border border-border bg-card p-3">
            <div className="flex -space-x-2.5">
              {previewClips.map((c) => {
                const thumb = mediaUrl(c.thumbUrl);
                return (
                  <div
                    key={c.id}
                    className="h-12 w-10 shrink-0 overflow-hidden rounded-lg border-2 border-cream bg-surface shadow-xs"
                  >
                    {thumb ? (
                      <img src={thumb} alt="" className="h-full w-full object-cover" />
                    ) : (
                      <div className="grid h-full w-full place-items-center text-muted">
                        <Clapperboard className="size-4" />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-ink">
                {count === 1 ? clips[0].title : `${count} clips seleccionados`}
              </p>
              <p className="font-mono text-xs text-muted">
                {formatBytes(totalBytes)}
                {count > 1 && clips.length > 4 ? ` · +${clips.length - 4} más` : ""}
              </p>
            </div>
          </div>
        )}

        {/* Advertencia si algún clip está usado en carruseles */}
        {usedTotal > 0 && (
          <div className="flex items-start gap-2.5 rounded-xl border border-pink-strong/55 bg-pink/30 px-3.5 py-2.5 text-xs text-ink">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" />
            <p>
              {count === 1
                ? `Este clip está usado en ${usedTotal} ${usedTotal === 1 ? "carrusel" : "carruseles"}.`
                : `Algunos clips seleccionados se usan en carruseles (${usedTotal} referencias).`}
            </p>
          </div>
        )}

        {/* Opción para borrar definitivamente desde la biblioteca */}
        {mode === "trash" && (
          <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-border bg-card/60 px-3.5 py-2.5 text-xs text-ink/85 hover:bg-card">
            <input
              type="checkbox"
              checked={permanentChecked}
              disabled={isPending}
              onChange={(e) => setPermanentChecked(e.target.checked)}
              className="mt-0.5 size-3.5 shrink-0 rounded border-ink/30 accent-ink"
            />
            <span>
              <strong className="font-semibold text-ink">
                Eliminar definitivamente del disco
              </strong>
              <span className="block text-muted">
                Salta la papelera y borra los archivos no compartidos (irreversible).
              </span>
            </span>
          </label>
        )}

        <DialogFooter>
          <button
            type="button"
            disabled={isPending}
            onClick={() => handleOpenChange(false)}
            className="rounded-full border border-border bg-card px-5 py-2.5 text-sm font-medium text-ink hover:bg-surface disabled:opacity-60"
          >
            Cancelar
          </button>
          <button
            type="button"
            disabled={isPending || count === 0}
            onClick={() => onConfirm({ permanent: isPermanent })}
            className={`inline-flex items-center justify-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition-transform hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-55 ${
              isPermanent
                ? "bg-pink-strong text-ink hover:bg-pink-strong/90"
                : "bg-ink text-cream hover:opacity-90"
            }`}
          >
            {isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Trash2 className="size-4" />
            )}
            {isPending
              ? isPermanent
                ? "Eliminando…"
                : "Moviendo…"
              : isPermanent
                ? "Eliminar definitivamente"
                : "Mover a papelera"}
          </button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
