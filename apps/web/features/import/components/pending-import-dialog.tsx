"use client";

import { AlertCircle, Film, Folder, FolderOpen, Loader2, Upload, Video } from "lucide-react";

import { formatBytes } from "@/lib/api";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { PendingImportState, PendingItem } from "../types";

interface PendingImportDialogProps {
  pending: PendingImportState | null;
  selectedKeys: Set<string>;
  validPendingItems: PendingItem[];
  selectedPendingItems: PendingItem[];
  selectedPendingBytes: number;
  allSelected: boolean;
  folderPathInput: string;
  showPathEntry: boolean;
  isUploading: boolean;
  isPickingFolder: boolean;
  onClose: () => void;
  onToggleShowPath: () => void;
  onFolderPathInputChange: (value: string) => void;
  onOpenFolderPicker: () => void;
  onScanFolder: (folderPath: string, recursive: boolean) => void;
  onToggleItem: (key: string) => void;
  onToggleAll: () => void;
  onConfirm: () => void;
}

export function PendingImportDialog({
  pending,
  selectedKeys,
  validPendingItems,
  selectedPendingItems,
  selectedPendingBytes,
  allSelected,
  folderPathInput,
  showPathEntry,
  isUploading,
  isPickingFolder,
  onClose,
  onToggleShowPath,
  onFolderPathInputChange,
  onOpenFolderPicker,
  onScanFolder,
  onToggleItem,
  onToggleAll,
  onConfirm,
}: PendingImportDialogProps) {
  return (
    <Dialog
      open={pending !== null}
      onOpenChange={(isOpen) => {
        if (!isOpen && !isUploading) onClose();
      }}
    >
      <DialogContent className="max-w-2xl">
        {pending && (
          <>
            <DialogHeader>
              <DialogTitle className="flex items-center gap-2">
                <span className="grid size-8 shrink-0 place-items-center rounded-xl bg-lime text-ink">
                  {pending.mode === "folder" ? (
                    <FolderOpen className="size-4" />
                  ) : (
                    <Film className="size-4" />
                  )}
                </span>
                <span className="truncate">{pending.title}</span>
              </DialogTitle>
              <DialogDescription>
                {pending.mode === "folder"
                  ? "Escaneamos la carpeta directamente en tu equipo, sin alertas del navegador. Elige qué videos importar."
                  : "Revisa los clips detectados y desmarca los que no quieras subir."}
              </DialogDescription>
            </DialogHeader>

            {pending.mode === "folder" && (
              <div className="space-y-2.5 rounded-card border border-border bg-card p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p
                    className="min-w-0 flex-1 truncate font-mono text-xs text-ink/75"
                    title={pending.folderPath}
                  >
                    {pending.folderPath || "Sin carpeta seleccionada"}
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={onToggleShowPath}
                      className="rounded-full border border-border bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface"
                    >
                      {showPathEntry ? "Ocultar ruta" : "Pegar ruta"}
                    </button>
                    <button
                      type="button"
                      disabled={isPickingFolder || isUploading}
                      onClick={onOpenFolderPicker}
                      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface disabled:opacity-60"
                    >
                      {isPickingFolder ? (
                        <Loader2 className="size-3 animate-spin" />
                      ) : (
                        <Folder className="size-3" />
                      )}
                      Cambiar carpeta
                    </button>
                  </div>
                </div>

                {showPathEntry && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (folderPathInput.trim()) {
                        onScanFolder(folderPathInput.trim(), pending.recursive);
                      }
                    }}
                    className="flex gap-2"
                  >
                    <input
                      type="text"
                      value={folderPathInput}
                      onChange={(e) => onFolderPathInputChange(e.target.value)}
                      placeholder="Ej: D:\Videos\MisClips"
                      className="min-w-0 flex-1 rounded-xl border border-border bg-cream px-3 py-1.5 font-mono text-xs text-ink placeholder:text-muted focus:border-ink focus:outline-none"
                    />
                    <button
                      type="submit"
                      disabled={isPickingFolder || !folderPathInput.trim()}
                      className="rounded-xl bg-ink px-3.5 py-1.5 text-xs font-medium text-cream disabled:opacity-50"
                    >
                      Escanear
                    </button>
                  </form>
                )}

                {pending.folderPath && (
                  <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-ink/80">
                    <input
                      type="checkbox"
                      checked={pending.recursive}
                      disabled={isPickingFolder || isUploading}
                      onChange={(e) => onScanFolder(pending.folderPath, e.target.checked)}
                      className="size-3.5 rounded border-ink/30 accent-ink"
                    />
                    Incluir subcarpetas
                  </label>
                )}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-lime-soft px-3 py-1 text-xs font-semibold text-ink">
                <Video className="size-3.5" />
                {pending.items.length === 1
                  ? "1 video encontrado"
                  : `${pending.items.length} videos encontrados`}
              </span>
              {selectedPendingItems.length > 0 && (
                <span className="rounded-full bg-surface px-3 py-1 font-mono text-xs font-medium text-ink">
                  {formatBytes(selectedPendingBytes)} seleccionados
                </span>
              )}
              {pending.ignoredCount > 0 && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-pink/65 px-3 py-1 text-xs font-medium text-ink">
                  <AlertCircle className="size-3.5" />
                  {pending.ignoredCount === 1
                    ? "1 archivo ignorado (no es video)"
                    : `${pending.ignoredCount} archivos ignorados (no son video)`}
                </span>
              )}
              {pending.mode === "folder" && pending.truncated && (
                <span className="rounded-full bg-lavender/45 px-3 py-1 text-xs font-medium text-ink">
                  Límite de 500 videos por lote
                </span>
              )}
            </div>

            {pending.items.length === 0 ? (
              <div className="flex flex-col items-center justify-center rounded-card border border-dashed border-border bg-card px-6 py-10 text-center">
                <Folder className="size-8 text-muted" />
                <p className="mt-3 text-sm font-semibold text-ink">
                  No se encontraron videos compatibles en esta carpeta
                </p>
                <p className="mt-1 max-w-sm text-xs text-muted">
                  Aceptamos MP4, MOV, M4V, WEBM, MKV y AVI. Elige otra carpeta o activa «Incluir subcarpetas».
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-medium text-muted">
                    {selectedPendingItems.length} de {validPendingItems.length} seleccionados
                  </span>
                  <button
                    type="button"
                    onClick={onToggleAll}
                    className="text-xs font-semibold text-ink hover:underline"
                  >
                    {allSelected ? "Deseleccionar todos" : "Seleccionar todos"}
                  </button>
                </div>

                <div className="max-h-[300px] space-y-1.5 overflow-y-auto rounded-card border border-border bg-card p-2">
                  {pending.items.map((it) => {
                    const checked = selectedKeys.has(it.key) && !it.tooLarge;
                    return (
                      <label
                        key={it.key}
                        className={`flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition-colors ${
                          it.tooLarge
                            ? "cursor-not-allowed opacity-55"
                            : checked
                              ? "cursor-pointer bg-lime-soft/55 hover:bg-lime-soft/80"
                              : "cursor-pointer hover:bg-surface/70"
                        }`}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          disabled={it.tooLarge || isUploading}
                          onChange={() => onToggleItem(it.key)}
                          className="size-4 shrink-0 rounded border-ink/30 accent-ink"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium text-ink">{it.name}</p>
                          {it.subtitle && (
                            <p className="truncate font-mono text-[11px] text-muted">
                              {it.subtitle}
                            </p>
                          )}
                        </div>
                        <span className="shrink-0 font-mono text-xs text-ink/70">
                          {formatBytes(it.size)}
                        </span>
                        {it.tooLarge && (
                          <span className="shrink-0 rounded-full bg-pink px-2 py-0.5 text-[10px] font-semibold text-ink">
                            &gt; 2 GB
                          </span>
                        )}
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            <DialogFooter>
              <button
                type="button"
                disabled={isUploading}
                onClick={onClose}
                className="rounded-full border border-border bg-card px-5 py-2.5 text-sm font-medium text-ink hover:bg-surface disabled:opacity-60"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={isUploading || selectedPendingItems.length === 0}
                onClick={onConfirm}
                className="inline-flex items-center justify-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.01] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isUploading ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <Upload className="size-4" />
                )}
                {isUploading
                  ? "Importando…"
                  : selectedPendingItems.length === 1
                    ? "Importar 1 video"
                    : `Importar ${selectedPendingItems.length} videos`}
              </button>
            </DialogFooter>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
