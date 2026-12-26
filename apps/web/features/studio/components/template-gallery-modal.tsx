"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import { ImagePlus, LayoutTemplate, Loader2, Trash2, X } from "lucide-react";

import {
  deleteTemplate,
  extractStyleFromImage,
  fetchTemplates,
  mediaUrl,
  type TemplateItem,
} from "@/lib/api";

interface TemplateGalleryModalProps {
  open: boolean;
  selectedId?: string | null;
  onClose: () => void;
  onSelect: (template: TemplateItem) => void;
}

export function TemplateGalleryModal({
  open,
  selectedId,
  onClose,
  onSelect,
}: TemplateGalleryModalProps) {
  const queryClient = useQueryClient();
  const [category, setCategory] = useState("todas");
  const [refName, setRefName] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["studio-templates", category],
    queryFn: () => fetchTemplates(category),
    enabled: open,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteTemplate(id),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["studio-templates"] });
      toast.success(res.message ?? "Plantilla eliminada.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo borrar.");
    },
  });

  const extractMutation = useMutation({
    mutationFn: (file: File) =>
      extractStyleFromImage({ file, name: refName.trim() || undefined }),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["studio-templates"] });
      setRefName("");
      if (res.warning) toast.warning(res.warning);
      else toast.success(res.message ?? "Estilo extraído desde la imagen.");
      onSelect(res.item);
      onClose();
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo leer la imagen.");
    },
  });

  const categories = data?.categories ?? [{ key: "todas", label: "Todas" }];
  const items = data?.items ?? [];

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4 backdrop-blur-[2px]"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 8 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 8 }}
            transition={{ duration: 0.22 }}
            className="flex max-h-[86vh] w-full max-w-4xl flex-col overflow-hidden rounded-panel border border-border bg-cream shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card px-6 py-4">
              <div className="flex items-center gap-3">
                <span className="grid size-10 place-items-center rounded-2xl bg-lime text-ink">
                  <LayoutTemplate className="size-5" />
                </span>
                <div>
                  <h2 className="text-lg font-bold text-ink">Galería de plantillas y estilos</h2>
                  <p className="text-xs text-muted">
                    Elige una estructura lista o extrae el estilo desde una imagen que te guste.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Cerrar galería"
                className="grid size-9 place-items-center rounded-full bg-surface text-ink hover:bg-border"
              >
                <X className="size-4" />
              </button>
            </header>

            <div className="flex-1 space-y-5 overflow-y-auto p-6">
              {/* Extraer estilo desde imagen de referencia */}
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-lavender/50 bg-lavender/20 p-4">
                <div className="min-w-[200px] flex-1 space-y-1">
                  <p className="text-sm font-semibold text-ink">
                    Copiar estilo desde una imagen de referencia
                  </p>
                  <p className="text-xs text-ink/75">
                    Sube un carrusel que te guste y sacamos su paleta, rasgos y composición.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    value={refName}
                    onChange={(e) => setRefName(e.target.value)}
                    placeholder="Nombre opcional"
                    className="h-9 w-40 rounded-full border border-border bg-cream px-3 text-xs text-ink focus:border-ink focus:outline-none"
                  />
                  <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-full bg-ink px-4 text-xs font-semibold text-cream hover:opacity-90">
                    {extractMutation.isPending ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <ImagePlus className="size-3.5" />
                    )}
                    {extractMutation.isPending ? "Analizando…" : "Subir referencia"}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="hidden"
                      disabled={extractMutation.isPending}
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) extractMutation.mutate(file);
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>
              </div>

              {/* Filtros por categoría */}
              <div className="flex flex-wrap gap-2">
                {categories.map((cat) => (
                  <button
                    key={cat.key}
                    type="button"
                    onClick={() => setCategory(cat.key)}
                    className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                      category === cat.key
                        ? "bg-ink text-cream"
                        : "border border-border bg-card text-ink/80 hover:bg-surface"
                    }`}
                  >
                    {cat.label}
                  </button>
                ))}
              </div>

              {isLoading ? (
                <div className="flex items-center gap-2 py-10 text-sm text-muted">
                  <Loader2 className="size-4 animate-spin" /> Cargando plantillas…
                </div>
              ) : items.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted">
                  No hay plantillas en esta categoría todavía.
                </div>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {items.map((tpl) => {
                    const palette = tpl.definition.palette ?? ["#dfe600", "#f2c1ea", "#ad99d5"];
                    const isSelected = selectedId === tpl.id;
                    return (
                      <article
                        key={tpl.id}
                        className={`group relative flex flex-col overflow-hidden rounded-2xl border bg-card transition-all hover:-translate-y-0.5 ${
                          isSelected ? "border-ink ring-2 ring-lime" : "border-border"
                        }`}
                      >
                        <div
                          className="relative flex h-32 items-center justify-between gap-3 p-4"
                          style={{ backgroundColor: palette[1] ?? "#f2c1ea" }}
                        >
                          {tpl.thumbnailUrl ? (
                            <img
                              src={mediaUrl(tpl.thumbnailUrl) ?? undefined}
                              alt={tpl.name}
                              className="h-full w-24 rounded-xl border border-cream/80 object-cover shadow"
                            />
                          ) : (
                            <div
                              className="flex h-full w-20 flex-col justify-between rounded-xl border border-black/10 p-2 shadow-sm"
                              style={{ backgroundColor: palette[0] ?? "#dfe600" }}
                            >
                              <span className="h-2 w-10 rounded-full bg-ink/80" />
                              <div className="space-y-1">
                                <span className="block h-1.5 w-full rounded bg-ink/35" />
                                <span className="block h-1.5 w-3/4 rounded bg-ink/25" />
                              </div>
                            </div>
                          )}

                          <div className="flex flex-col items-end gap-1.5 self-start">
                            <span className="rounded-full bg-cream/90 px-2.5 py-0.5 font-mono text-[10px] font-semibold text-ink">
                              {tpl.format}
                            </span>
                            {tpl.definition.slide_count ? (
                              <span className="rounded-full bg-ink/80 px-2 py-0.5 text-[10px] font-medium text-cream">
                                {tpl.definition.slide_count} slides
                              </span>
                            ) : null}
                          </div>

                          {!tpl.isBuiltin && (
                            <button
                              type="button"
                              aria-label={`Eliminar ${tpl.name}`}
                              disabled={deleteMutation.isPending}
                              onClick={() => deleteMutation.mutate(tpl.id)}
                              className="absolute bottom-2 right-2 grid size-7 place-items-center rounded-full bg-cream/90 text-ink opacity-0 shadow transition-opacity hover:bg-pink group-hover:opacity-100"
                            >
                              <Trash2 className="size-3.5" />
                            </button>
                          )}
                        </div>

                        <div className="flex flex-1 flex-col justify-between gap-3 p-4">
                          <div className="space-y-1">
                            <h3 className="text-sm font-bold text-ink">{tpl.name}</h3>
                            <p className="line-clamp-2 text-xs text-muted">{tpl.description}</p>
                          </div>

                          <div className="space-y-3">
                            <div className="flex items-center gap-1.5">
                              {palette.slice(0, 5).map((hex, i) => (
                                <span
                                  key={`${tpl.id}-${hex}-${i}`}
                                  className="size-5 rounded-full border border-black/10"
                                  style={{ backgroundColor: hex }}
                                  title={hex}
                                />
                              ))}
                            </div>
                            <button
                              type="button"
                              onClick={() => {
                                onSelect(tpl);
                                onClose();
                              }}
                              className={`w-full rounded-full py-2 text-xs font-semibold transition-colors ${
                                isSelected
                                  ? "bg-lime text-ink"
                                  : "bg-ink text-cream hover:opacity-90"
                              }`}
                            >
                              {isSelected ? "Seleccionada" : "Usar plantilla"}
                            </button>
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
