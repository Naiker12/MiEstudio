"use client";

import { DatabaseBackup, Loader2, Shield } from "lucide-react";

import { formatBytes, type BackupEntry } from "@/lib/api";

interface PrivacyBackupPanelProps {
  allowCloudFrames: boolean;
  isLoading: boolean;
  savingPrivacy: boolean;
  backups: BackupEntry[];
  creatingBackup: boolean;
  onToggleCloudFrames: () => void;
  onCreateBackup: () => void;
}

export function PrivacyBackupPanel({
  allowCloudFrames,
  isLoading,
  savingPrivacy,
  backups,
  creatingBackup,
  onToggleCloudFrames,
  onCreateBackup,
}: PrivacyBackupPanelProps) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="flex flex-col justify-between gap-4 rounded-panel border border-border bg-card p-6 sm:flex-row sm:items-center">
        <div className="flex items-start gap-3">
          <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-surface text-ink">
            <Shield className="size-4" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">
              Permitir enviar fotogramas a la nube
            </h2>
            <p className="text-sm text-muted">
              Desactívalo para mantener los fotogramas de tus videos dentro de tu equipo.
            </p>
          </div>
        </div>
        <button
          type="button"
          role="switch"
          aria-checked={allowCloudFrames}
          disabled={savingPrivacy || isLoading}
          onClick={onToggleCloudFrames}
          className={`relative h-8 w-14 shrink-0 rounded-full p-1 transition-colors disabled:opacity-60 ${
            allowCloudFrames ? "bg-lime" : "bg-surface"
          }`}
        >
          <span
            className={`block size-6 rounded-full bg-cream shadow transition-transform ${
              allowCloudFrames ? "translate-x-6" : "translate-x-0"
            }`}
          />
        </button>
      </section>

      <section className="rounded-panel border border-border bg-card p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <DatabaseBackup className="size-4 text-ink" />
            <h2 className="text-base font-semibold text-ink">Copia de seguridad</h2>
          </div>
          <button
            type="button"
            disabled={creatingBackup}
            onClick={onCreateBackup}
            className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream hover:opacity-90 disabled:opacity-60"
          >
            {creatingBackup ? <Loader2 className="size-3.5 animate-spin" /> : null}
            Crear respaldo ahora
          </button>
        </div>
        <p className="mt-1 text-xs text-muted">
          Guarda un respaldo completo de tu biblioteca sin cerrar la aplicación.
        </p>
        {backups.length > 0 && (
          <ul className="mt-3 space-y-1.5 text-xs">
            {backups.slice(0, 3).map((b) => (
              <li
                key={b.filename}
                className="flex items-center justify-between rounded-xl border border-border bg-cream px-3 py-1.5"
              >
                <code className="truncate font-mono text-ink">{b.filename}</code>
                <span className="shrink-0 text-muted">{formatBytes(b.size)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
