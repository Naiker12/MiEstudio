"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  Check,
  CheckCircle2,
  Loader2,
  Minus,
  RotateCcw,
  Trash2,
} from "lucide-react";

import {
  emptyTrash,
  fetchDuplicates,
  fetchTrash,
  formatBytes,
  formatDuration,
  keepAllDuplicates,
  mediaUrl,
  purgeAssets,
  resolveDuplicateGroup,
  restoreProject,
  restoreTrashedAsset,
  undoDuplicateGroup,
  type DuplicateGroupInfo,
} from "@/lib/api";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DeleteClipDialog,
  type DeleteClipTarget,
} from "@/components/ui/delete-clip-dialog";

export function DuplicatesView() {
  const queryClient = useQueryClient();
  const [pulseTrash, setPulseTrash] = useState(false);
  const [confirmEmptyOpen, setConfirmEmptyOpen] = useState(false);
  const [permanentTarget, setPermanentTarget] = useState<DeleteClipTarget | null>(null);
  const [resolvedBanner, setResolvedBanner] = useState<{
    groupId: string;
    label: string;
    freedBytes: number;
  } | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["duplicates"],
    queryFn: fetchDuplicates,
  });

  const { data: trashData } = useQuery({
    queryKey: ["trash"],
    queryFn: fetchTrash,
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["duplicates"] });
    void queryClient.invalidateQueries({ queryKey: ["trash"] });
    void queryClient.invalidateQueries({ queryKey: ["assets"] });
    void queryClient.invalidateQueries({ queryKey: ["projects"] });
    void queryClient.invalidateQueries({ queryKey: ["collections"] });
  };

  const restoreProjectMutation = useMutation({
    mutationFn: (projectId: string) => restoreProject(projectId),
    onSuccess: (res) => {
      invalidateAll();
      toast.success(res.message ?? "Carrusel restaurado.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo restaurar el carrusel.");
    },
  });

  const emptyTrashMutation = useMutation({
    mutationFn: emptyTrash,
    onSuccess: (res) => {
      setConfirmEmptyOpen(false);
      invalidateAll();
      toast.success(res.message ?? "Papelera vaciada definitivamente.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo vaciar la papelera.");
    },
  });

  const purgeOneMutation = useMutation({
    mutationFn: (assetId: string) => purgeAssets([assetId]),
    onSuccess: (res) => {
      setPermanentTarget(null);
      invalidateAll();
      toast.success(res.message ?? "Clip eliminado definitivamente.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo eliminar el clip.");
    },
  });

  const restoreMutation = useMutation({
    mutationFn: (assetId: string) => restoreTrashedAsset(assetId),
    onSuccess: (res) => {
      invalidateAll();
      toast.success(res.message ?? "Clip restaurado en tu biblioteca.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo restaurar el clip.");
    },
  });

  const groups = data?.groups ?? [];
  const trashed = trashData?.assets ?? data?.trashedItems ?? [];
  const trashedProjects = trashData?.projects ?? [];
  const totalReclaimable = data?.totalReclaimableBytes ?? 0;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-ink">Duplicados</h1>
          <p className="mt-1 text-sm text-muted">
            La IA detecta tomas idénticas o repetidas para ahorrar espacio sin borrar originales de inmediato.
          </p>
        </div>

        {/* B15: Icono de papelera que late cuando caen duplicados */}
        <motion.span
          animate={pulseTrash ? { scale: [1, 1.18, 1] } : { scale: 1 }}
          transition={{ duration: 0.45 }}
          className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-semibold text-ink"
        >
          <Trash2 className="size-4" />
          {formatBytes(totalReclaimable)} por liberar
        </motion.span>
      </header>

      {/* B16: Banner de espacio liberado con deshacer */}
      <AnimatePresence>
        {resolvedBanner && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            className="flex flex-wrap items-center justify-between gap-3 rounded-card bg-lime px-5 py-3 text-sm font-medium text-ink"
          >
            <span className="inline-flex items-center gap-2">
              <CheckCircle2 className="size-4" />
              Liberaste <strong>{formatBytes(resolvedBanner.freedBytes)}</strong> de «
              {resolvedBanner.label}» (movido a la papelera segura).
            </span>
            <button
              type="button"
              onClick={async () => {
                const res = await undoDuplicateGroup(resolvedBanner.groupId);
                setResolvedBanner(null);
                invalidateAll();
                toast.success(res.message ?? "Grupo restaurado.");
              }}
              className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-1.5 text-xs font-medium text-cream"
            >
              <RotateCcw className="size-3.5" /> Deshacer
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {isLoading ? (
        <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" /> Buscando duplicados…
        </div>
      ) : groups.length === 0 ? (
        <div className="flex min-h-[260px] flex-col items-center justify-center rounded-panel border border-dashed border-border bg-card p-8 text-center">
          <span className="grid size-14 place-items-center rounded-full bg-lime text-ink">
            <Check className="size-7" strokeWidth={2.6} />
          </span>
          <h2 className="mt-4 text-xl font-bold text-ink">Biblioteca limpia</h2>
          <p className="mt-1 max-w-md text-sm text-muted">
            No encontramos videos idénticos ni tomas repetidas en este momento.
          </p>
        </div>
      ) : (
        <div className="space-y-5">
          {groups.map((group) => (
            <DuplicateGroupCard
              key={group.id}
              group={group}
              onResolved={(freedBytes) => {
                setPulseTrash(true);
                setTimeout(() => setPulseTrash(false), 600);
                setResolvedBanner({
                  groupId: group.id,
                  label: group.label,
                  freedBytes,
                });
                invalidateAll();
              }}
              onKeepAll={() => {
                invalidateAll();
              }}
            />
          ))}
        </div>
      )}

      {/* Papelera segura propia (videos y carruseles) */}
      {(trashed.length > 0 || trashedProjects.length > 0) && (
        <section className="space-y-4 rounded-panel border border-border bg-card p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-ink">
                Papelera ({trashed.length + trashedProjects.length})
              </h2>
              <p className="text-xs text-muted">
                Restaura lo que necesites o vacía la papelera para liberar espacio de forma definitiva.
              </p>
            </div>
            <button
              type="button"
              disabled={emptyTrashMutation.isPending}
              onClick={() => setConfirmEmptyOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream hover:opacity-90 disabled:opacity-50"
            >
              <Trash2 className="size-3.5" />
              {emptyTrashMutation.isPending ? "Vaciando…" : "Vaciar papelera"}
            </button>
          </div>
          {trashed.length > 0 && (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {trashed.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center gap-3 rounded-2xl border border-border bg-cream p-2.5"
                >
                  <div className="h-14 w-12 shrink-0 overflow-hidden rounded-lg bg-surface">
                    {item.thumbUrl && (
                      <img
                        src={mediaUrl(item.thumbUrl) ?? undefined}
                        alt=""
                        className="h-full w-full object-cover opacity-70"
                      />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-semibold text-ink">{item.title}</p>
                    <p className="text-[11px] text-muted">{formatBytes(item.size)}</p>
                    <div className="mt-1 flex items-center gap-3">
                      <button
                        type="button"
                        onClick={() => restoreMutation.mutate(item.id)}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-ink hover:underline"
                      >
                        <RotateCcw className="size-3" /> Restaurar
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setPermanentTarget({
                            id: item.id,
                            title: item.title,
                            size: item.size,
                            thumbUrl: item.thumbUrl,
                          })
                        }
                        aria-label={`Eliminar definitivamente ${item.title}`}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-ink/70 hover:text-ink hover:underline"
                      >
                        <Trash2 className="size-3" /> Borrar
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
          {trashedProjects.length > 0 && (
            <div className="space-y-2 border-t border-border pt-3">
              <p className="text-xs font-semibold text-muted">Carruseles en papelera</p>
              <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                {trashedProjects.map((proj) => (
                  <div
                    key={proj.id}
                    className="flex items-center justify-between gap-2 rounded-2xl border border-border bg-cream px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-ink">{proj.title}</p>
                      <p className="text-[11px] text-muted">{proj.slidesCount} diapositivas</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => restoreProjectMutation.mutate(proj.id)}
                      className="shrink-0 inline-flex items-center gap-1 text-[11px] font-semibold text-ink hover:underline"
                    >
                      <RotateCcw className="size-3" /> Restaurar
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      <DeleteClipDialog
        open={permanentTarget !== null}
        clips={permanentTarget ? [permanentTarget] : []}
        mode="permanent"
        isPending={purgeOneMutation.isPending}
        onOpenChange={(open) => {
          if (!open) setPermanentTarget(null);
        }}
        onConfirm={() => {
          if (permanentTarget) purgeOneMutation.mutate(permanentTarget.id);
        }}
      />

      <Dialog
        open={confirmEmptyOpen}
        onOpenChange={(open) => {
          if (!emptyTrashMutation.isPending) setConfirmEmptyOpen(open);
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2.5">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-pink-strong/35 text-ink">
                <Trash2 className="size-4.5" />
              </span>
              ¿Vaciar toda la papelera?
            </DialogTitle>
            <DialogDescription>
              Se eliminarán definitivamente{" "}
              <strong>{trashed.length}</strong> {trashed.length === 1 ? "clip" : "clips"} y{" "}
              <strong>{trashedProjects.length}</strong>{" "}
              {trashedProjects.length === 1 ? "carrusel" : "carruseles"}. Esta acción no se puede deshacer.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <button
              type="button"
              disabled={emptyTrashMutation.isPending}
              onClick={() => setConfirmEmptyOpen(false)}
              className="rounded-full border border-border bg-card px-5 py-2.5 text-sm font-medium text-ink hover:bg-surface"
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={emptyTrashMutation.isPending}
              onClick={() => emptyTrashMutation.mutate()}
              className="inline-flex items-center justify-center gap-2 rounded-full bg-pink-strong px-5 py-2.5 text-sm font-semibold text-ink hover:bg-pink-strong/90 disabled:opacity-55"
            >
              {emptyTrashMutation.isPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Trash2 className="size-4" />
              )}
              {emptyTrashMutation.isPending ? "Vaciando…" : "Vaciar papelera"}
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function DuplicateGroupCard({
  group,
  onResolved,
  onKeepAll,
}: {
  group: DuplicateGroupInfo;
  onResolved: (freedBytes: number) => void;
  onKeepAll: () => void;
}) {
  const [keepSet, setKeepSet] = useState<string[]>(() =>
    group.items.filter((i) => i.isRecommended).map((i) => i.assetId),
  );
  const [resolving, setResolving] = useState(false);

  const toggleKeep = (assetId: string) => {
    setKeepSet((prev) => {
      if (prev.includes(assetId)) {
        if (prev.length === 1) return prev; // Siempre conservar al menos 1
        return prev.filter((id) => id !== assetId);
      }
      return [...prev, assetId];
    });
  };

  const discardIds = group.items
    .map((i) => i.assetId)
    .filter((id) => !keepSet.includes(id));

  const handleResolve = async () => {
    setResolving(true);
    try {
      const res = await resolveDuplicateGroup(group.id, keepSet, discardIds);
      onResolved(res.freedBytes);
    } catch {
      toast.error("No se pudo resolver el grupo.");
    } finally {
      setResolving(false);
    }
  };

  return (
    <motion.section
      layout
      className="rounded-panel border border-border bg-card p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-ink">{group.label}</h2>
          <p className="text-sm text-muted">
            {group.count} tomas {group.reason === "sha256" ? "idénticas" : "muy parecidas"} ·{" "}
            {formatBytes(group.totalSize)}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={resolving}
            onClick={async () => {
              const res = await keepAllDuplicates(group.id);
              onKeepAll();
              toast.success(res.message ?? "Se conservaron todas las tomas.");
            }}
            className="rounded-full border border-border bg-cream px-4 py-2 text-xs font-medium text-ink hover:bg-surface"
          >
            Conservar todas
          </button>
          <button
            type="button"
            disabled={resolving || discardIds.length === 0}
            onClick={() => void handleResolve()}
            className="rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream disabled:opacity-40"
          >
            Conservar {keepSet.length}, quitar {discardIds.length}
          </button>
        </div>
      </div>

      {/* B15 + B16: tarjetas de decisión con layout */}
      <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
        {group.items.map((item) => {
          const keeping = keepSet.includes(item.assetId);
          return (
            <motion.button
              key={item.assetId}
              type="button"
              layout
              onClick={() => toggleKeep(item.assetId)}
              className="group text-left focus:outline-none"
            >
              <div
                className={`relative aspect-[3/4] overflow-hidden rounded-card border-2 bg-surface transition-all ${
                  keeping ? "border-ink" : "border-transparent opacity-80"
                }`}
              >
                {item.thumbUrl && (
                  <img
                    src={mediaUrl(item.thumbUrl) ?? undefined}
                    alt={item.title}
                    className="h-full w-full object-cover"
                  />
                )}
                <span
                  className={`absolute left-2.5 top-2.5 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold text-ink shadow ${
                    keeping ? "bg-lime" : "bg-pink"
                  }`}
                >
                  {keeping ? (
                    <>
                      <Check className="size-3.5" strokeWidth={2.8} /> Conservar
                    </>
                  ) : (
                    <>
                      <Minus className="size-3.5" /> Quitar
                    </>
                  )}
                </span>
                <span className="absolute bottom-2.5 left-2.5 rounded-full bg-ink/80 px-2 py-0.5 font-mono text-[11px] text-cream">
                  {formatDuration(item.duration)}
                </span>
              </div>
              <p className="mt-2 truncate text-sm font-semibold text-ink">
                {item.isRecommended ? "Toma original" : "Duplicada"}
              </p>
              <p className="text-xs text-muted">
                {item.isRecommended
                  ? `(Mejor calidad · ${item.width}×${item.height})`
                  : `${formatBytes(item.size)} · ${item.width}×${item.height}`}
              </p>
            </motion.button>
          );
        })}
      </div>
    </motion.section>
  );
}
