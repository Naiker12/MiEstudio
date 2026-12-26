"use client";

import { Cpu, FolderSync, RefreshCw, Save } from "lucide-react";

import type {
  SystemCapabilitiesResponse,
  SystemRequirementsResponse,
  WatcherStatus,
} from "@/lib/api";

interface WatcherRequirementsPanelProps {
  watchDirValue: string;
  watcher?: WatcherStatus;
  savingWatchDir: boolean;
  scanningWatch: boolean;
  requirements?: SystemRequirementsResponse;
  capabilities?: SystemCapabilitiesResponse;
  checkingReqs: boolean;
  reindexing: boolean;
  onWatchDirChange: (value: string) => void;
  onSaveWatchDir: () => void;
  onScanWatchNow: () => void;
  onRecheckRequirements: () => void;
  onReindexLibrary: () => void;
}

export function WatcherRequirementsPanel({
  watchDirValue,
  watcher,
  savingWatchDir,
  scanningWatch,
  requirements,
  capabilities,
  checkingReqs,
  reindexing,
  onWatchDirChange,
  onSaveWatchDir,
  onScanWatchNow,
  onRecheckRequirements,
  onReindexLibrary,
}: WatcherRequirementsPanelProps) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="space-y-3 rounded-panel border border-border bg-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <FolderSync className="size-4 text-ink" />
            <h2 className="text-base font-semibold text-ink">Carpeta vigilada</h2>
          </div>
          <span
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              watcher?.enabled ? "bg-lime text-ink" : "bg-surface text-muted"
            }`}
          >
            {watcher?.enabled ? "Activa" : "Desactivada"}
          </span>
        </div>
        <p className="text-xs text-muted">
          Copia videos a una carpeta de tu PC y MiEstudio los importará automáticamente (sin borrar tus originales).
        </p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            value={watchDirValue}
            onChange={(e) => onWatchDirChange(e.target.value)}
            placeholder="Ejemplo: D:\Videos\Entrada"
            className="flex-1 rounded-xl border border-border bg-cream px-3 py-2 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-ink focus:outline-none"
          />
          <button
            type="button"
            disabled={savingWatchDir}
            onClick={onSaveWatchDir}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-lime px-4 py-2 text-xs font-semibold text-ink hover:opacity-90 disabled:opacity-50"
          >
            <Save className="size-3.5" />
            Guardar
          </button>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
          <span>
            {watcher?.lastError
              ? `Aviso: ${watcher.lastError}`
              : watcher?.enabled
                ? `Importados en esta sesión: ${watcher.importedCount}`
                : "Déjalo vacío para desactivar."}
          </span>
          {watcher?.enabled && (
            <button
              type="button"
              disabled={scanningWatch}
              onClick={onScanWatchNow}
              className="inline-flex items-center gap-1 rounded-full border border-border bg-cream px-3 py-1 font-medium text-ink hover:bg-surface disabled:opacity-50"
            >
              <RefreshCw className={`size-3 ${scanningWatch ? "animate-spin" : ""}`} />
              Escanear ahora
            </button>
          )}
        </div>
      </section>

      <section className="space-y-3 rounded-panel border border-border bg-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Cpu className="size-4 text-ink" />
            <h2 className="text-base font-semibold text-ink">
              Requisitos y modelos recomendados
            </h2>
          </div>
          <button
            type="button"
            disabled={checkingReqs}
            onClick={onRecheckRequirements}
            className="inline-flex items-center gap-1 rounded-full border border-border bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface disabled:opacity-50"
          >
            <RefreshCw className={`size-3 ${checkingReqs ? "animate-spin" : ""}`} />
            Recomprobar
          </button>
        </div>
        {requirements && (
          <>
            <ul className="space-y-2 text-xs">
              {requirements.checks.map((chk) => (
                <li
                  key={chk.key}
                  className="flex items-start justify-between gap-3 rounded-xl border border-border bg-cream px-3 py-2"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-ink">{chk.label}</p>
                    <p className="truncate text-[11px] text-muted">
                      {chk.ok ? chk.detail : chk.fix}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      chk.ok ? "bg-lime text-ink" : "bg-pink/70 text-ink"
                    }`}
                  >
                    {chk.ok ? "Listo" : "Opcional / Falta"}
                  </span>
                </li>
              ))}
            </ul>
            <p className="rounded-xl bg-lime-soft/70 px-3 py-2 text-xs text-ink">
              <strong>Recomendado:</strong> {requirements.recommendedModel}
              {requirements.ramGb != null ? ` · RAM: ${requirements.ramGb} GB` : ""}
              {requirements.diskFreeGb != null
                ? ` · Disco libre: ${requirements.diskFreeGb} GB`
                : ""}
            </p>
          </>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs">
          <div className="min-w-0">
            <p className="font-semibold text-ink">
              Búsqueda inteligente:{" "}
              <span
                className={
                  capabilities?.semanticSearch.active ? "text-emerald-700" : "text-muted"
                }
              >
                {capabilities?.semanticSearch.label ?? "Comprobando…"}
              </span>
            </p>
            {capabilities && (
              <p className="truncate text-[11px] text-muted">
                {capabilities.semanticSearch.assetsCount} clips activos ·{" "}
                {capabilities.semanticSearch.vectorsCount} vectores
              </p>
            )}
          </div>
          <button
            type="button"
            disabled={reindexing}
            onClick={onReindexLibrary}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-ink px-3.5 py-1.5 text-xs font-medium text-cream hover:opacity-90 disabled:opacity-50"
          >
            <RefreshCw className={`size-3 ${reindexing ? "animate-spin" : ""}`} />
            {reindexing ? "Reindexando…" : "Reindexar"}
          </button>
        </div>
      </section>
    </div>
  );
}
