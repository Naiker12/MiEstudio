"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CheckCircle2, Cloud, ExternalLink, HardDrive, Lock, Palette, Unlink } from "lucide-react";

import {
  disconnectIntegration,
  fetchIntegrationsStatus,
  startIntegrationAuth,
} from "@/lib/api";

export function ConnectionsPanel() {
  const queryClient = useQueryClient();
  const { data } = useQuery({
    queryKey: ["integrations-status"],
    queryFn: fetchIntegrationsStatus,
  });

  const connectMutation = useMutation({
    mutationFn: (provider: "canva" | "gdrive") => startIntegrationAuth(provider),
    onSuccess: (res) => {
      window.open(res.authorizeUrl, "_blank", "noopener,noreferrer");
      toast.info("Completa la autorización en la nueva pestaña.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo iniciar la conexión.");
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (provider: "canva" | "gdrive") => disconnectIntegration(provider),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["integrations-status"] });
      toast.success(res.message ?? "Desconectado.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo desconectar.");
    },
  });

  const canva = data?.canva;
  const gdrive = data?.gdrive;

  return (
    <section className="space-y-4 rounded-panel border border-border bg-card p-6">
      <div>
        <h2 className="text-lg font-bold text-ink">Conexiones externas</h2>
        <p className="text-sm text-muted">
          Opcionales. Todo el estudio funciona en tu computador aunque no conectes ninguna cuenta.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        {/* Canva Connect */}
        <article className="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-cream p-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 text-sm font-bold text-ink">
                <Palette className="size-4" /> Canva Connect
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  canva?.connected
                    ? "bg-lime text-ink"
                    : canva?.configured
                      ? "bg-lavender/45 text-ink"
                      : "bg-surface text-muted"
                }`}
              >
                {canva?.connected
                  ? "Conectado"
                  : canva?.configured
                    ? "Listo para conectar"
                    : "Sin configurar"}
              </span>
            </div>
            <p className="text-xs leading-relaxed text-muted">
              Importa carruseles PPTX editables directo a tu cuenta. Usa solo el permiso mínimo de
              escritura de contenido y dirección local <code className="text-ink">127.0.0.1</code>.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {canva?.connected ? (
              <button
                type="button"
                onClick={() => disconnectMutation.mutate("canva")}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-1.5 text-xs font-medium text-ink hover:bg-surface"
              >
                <Unlink className="size-3.5" /> Desconectar
              </button>
            ) : (
              <button
                type="button"
                disabled={!canva?.configured || connectMutation.isPending}
                onClick={() => connectMutation.mutate("canva")}
                className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-1.5 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-45"
              >
                <ExternalLink className="size-3.5" />
                {canva?.configured ? "Conectar Canva" : "Agregar claves en .env"}
              </button>
            )}
          </div>
        </article>

        {/* Google Drive */}
        <article className="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-cream p-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-2 text-sm font-bold text-ink">
                <HardDrive className="size-4" /> Google Drive
              </span>
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                  gdrive?.connected
                    ? "bg-lime text-ink"
                    : gdrive?.configured
                      ? "bg-lavender/45 text-ink"
                      : "bg-surface text-muted"
                }`}
              >
                {gdrive?.connected
                  ? "Conectado"
                  : gdrive?.configured
                    ? "Listo para conectar"
                    : "Sin configurar"}
              </span>
            </div>
            <p className="text-xs leading-relaxed text-muted">
              {gdrive?.note ??
                "Permiso mínimo para leer únicamente los videos que elijas con el selector."}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            {gdrive?.connected ? (
              <button
                type="button"
                onClick={() => disconnectMutation.mutate("gdrive")}
                className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-1.5 text-xs font-medium text-ink hover:bg-surface"
              >
                <Unlink className="size-3.5" /> Desconectar
              </button>
            ) : (
              <button
                type="button"
                disabled={!gdrive?.configured || connectMutation.isPending}
                onClick={() => connectMutation.mutate("gdrive")}
                className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-1.5 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-45"
              >
                <ExternalLink className="size-3.5" />
                {gdrive?.configured ? "Conectar Google Drive" : "Agregar claves en .env"}
              </button>
            )}
          </div>
        </article>
      </div>

      <div className="flex flex-wrap gap-3 rounded-2xl border border-border/70 bg-surface/60 px-4 py-3 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <Lock className="size-3.5 text-ink" />
          <strong className="text-ink">Celular por red local:</strong> desactivado por seguridad
          hasta añadir contraseña de acceso.
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Cloud className="size-3.5 text-ink" />
          <strong className="text-ink">Dropbox:</strong> oculto hasta habilitar su conector.
        </span>
        <span className="inline-flex items-center gap-1.5">
          <CheckCircle2 className="size-3.5 text-ink" />
          Las claves y tokens se quedan solo en tu servidor local.
        </span>
      </div>
    </section>
  );
}
