"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ImagePlus, Loader2, Pencil, Plus, Save, Trash2, X } from "lucide-react";

import {
  createBrandKit,
  deleteBrandKit,
  fetchBrandKits,
  mediaUrl,
  updateBrandKit,
  uploadBrandLogo,
  type BrandKitItem,
} from "@/lib/api";

const EMPTY_FORM = {
  name: "",
  handle: "",
  primaryColor: "#dfe600",
  secondaryColor: "#f2c1ea",
  accentColor: "#ad99d5",
  darkColor: "#2b2723",
  fontHeading: "Space Mono",
  fontBody: "Outfit",
  tone: "cercano y creativo",
  forbiddenPhrases: "",
};

export function BrandsManager() {
  const queryClient = useQueryClient();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);

  const { data, isLoading } = useQuery({
    queryKey: ["brand-kits"],
    queryFn: fetchBrandKits,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["brand-kits"] });
  };

  const createMutation = useMutation({
    mutationFn: () => createBrandKit(form),
    onSuccess: (res) => {
      invalidate();
      setCreating(false);
      setForm(EMPTY_FORM);
      toast.success(res.message ?? "Marca creada.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "No se pudo crear la marca."),
  });

  const updateMutation = useMutation({
    mutationFn: (brandId: string) => updateBrandKit(brandId, form),
    onSuccess: (res) => {
      invalidate();
      setEditingId(null);
      toast.success(res.message ?? "Marca actualizada.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "No se pudo actualizar."),
  });

  const deleteMutation = useMutation({
    mutationFn: (brandId: string) => deleteBrandKit(brandId),
    onSuccess: (res) => {
      invalidate();
      toast.success(res.message ?? "Marca eliminada.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "No se pudo eliminar."),
  });

  const logoMutation = useMutation({
    mutationFn: ({ brandId, file }: { brandId: string; file: File }) =>
      uploadBrandLogo(brandId, file),
    onSuccess: (res) => {
      invalidate();
      toast.success(res.message ?? "Logo actualizado.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "No se pudo subir el logo."),
  });

  const startEdit = (kit: BrandKitItem) => {
    setCreating(false);
    setEditingId(kit.id);
    setForm({
      name: kit.name,
      handle: kit.handle,
      primaryColor: kit.primaryColor,
      secondaryColor: kit.secondaryColor,
      accentColor: kit.accentColor,
      darkColor: kit.darkColor,
      fontHeading: kit.fontHeading ?? "Space Mono",
      fontBody: kit.fontBody ?? "Outfit",
      tone: kit.tone ?? "",
      forbiddenPhrases: kit.forbiddenPhrases ?? "",
    });
  };

  const kits = data?.items ?? [];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-ink">Marcas</h1>
          <p className="mt-1 text-sm text-muted">
            Define logo, paleta, tipografías, tono de voz y frases prohibidas para tus carruseles.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setEditingId(null);
            setForm(EMPTY_FORM);
            setCreating(true);
          }}
          className="inline-flex items-center gap-2 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
        >
          <Plus className="size-4" /> Nueva marca
        </button>
      </header>

      {(creating || editingId) && (
        <section className="space-y-4 rounded-panel border-2 border-ink/15 bg-card p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-bold text-ink">
              {creating ? "Crear nueva marca" : "Editar marca"}
            </h2>
            <button
              type="button"
              onClick={() => {
                setCreating(false);
                setEditingId(null);
              }}
              className="grid size-8 place-items-center rounded-full bg-surface text-ink"
            >
              <X className="size-4" />
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="space-y-1 text-xs font-semibold text-ink">
              Nombre
              <input
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                placeholder="Mi marca creativa"
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs font-semibold text-ink">
              Usuario / Handle
              <input
                value={form.handle}
                onChange={(e) => setForm((f) => ({ ...f, handle: e.target.value }))}
                placeholder="@mimarca"
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs font-semibold text-ink">
              Fuente de titulares
              <input
                value={form.fontHeading}
                onChange={(e) => setForm((f) => ({ ...f, fontHeading: e.target.value }))}
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs font-semibold text-ink">
              Fuente de texto
              <input
                value={form.fontBody}
                onChange={(e) => setForm((f) => ({ ...f, fontBody: e.target.value }))}
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs font-semibold text-ink sm:col-span-2">
              Tono de voz
              <input
                value={form.tone}
                onChange={(e) => setForm((f) => ({ ...f, tone: e.target.value }))}
                placeholder="cálido, cercano y directo"
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
            <label className="space-y-1 text-xs font-semibold text-ink sm:col-span-2">
              Frases o palabras prohibidas
              <input
                value={form.forbiddenPhrases}
                onChange={(e) => setForm((f) => ({ ...f, forbiddenPhrases: e.target.value }))}
                placeholder="Separadas por comas (ej: viral, garantizado, hazte rico)"
                className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm font-normal focus:border-ink focus:outline-none"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {(
              [
                ["primaryColor", "Principal"],
                ["secondaryColor", "Secundario"],
                ["accentColor", "Acento"],
                ["darkColor", "Oscuro"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 rounded-xl border border-border bg-cream p-2 text-xs font-medium text-ink">
                <input
                  type="color"
                  value={form[key]}
                  onChange={(e) => setForm((f) => ({ ...f, [key]: e.target.value }))}
                  className="size-8 cursor-pointer rounded-lg border-0 bg-transparent p-0"
                />
                <span>{label}</span>
              </label>
            ))}
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              disabled={createMutation.isPending || updateMutation.isPending || !form.name.trim()}
              onClick={() => {
                if (creating) createMutation.mutate();
                else if (editingId) updateMutation.mutate(editingId);
              }}
              className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream disabled:opacity-50"
            >
              <Save className="size-4" />
              {creating ? "Crear marca" : "Guardar cambios"}
            </button>
          </div>
        </section>
      )}

      {isLoading ? (
        <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" /> Cargando marcas…
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {kits.map((kit) => (
            <article
              key={kit.id}
              className="flex flex-col justify-between gap-4 rounded-panel border border-border bg-card p-5"
            >
              <div className="space-y-3">
                <div className="flex items-center gap-3">
                  <div
                    className="grid size-12 shrink-0 place-items-center overflow-hidden rounded-2xl border border-border text-sm font-bold text-ink"
                    style={{ backgroundColor: kit.primaryColor }}
                  >
                    {kit.logoUrl ? (
                      <img
                        src={mediaUrl(kit.logoUrl) ?? undefined}
                        alt={kit.name}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      kit.name.slice(0, 2).toUpperCase()
                    )}
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-base font-bold text-ink">{kit.name}</h3>
                    <p className="truncate text-xs text-muted">{kit.handle || "Sin @usuario"}</p>
                  </div>
                </div>

                <div className="flex gap-1.5">
                  {[kit.primaryColor, kit.secondaryColor, kit.accentColor, kit.darkColor].map(
                    (hex, i) => (
                      <span
                        key={`${kit.id}-${i}`}
                        className="size-6 rounded-full border border-black/10"
                        style={{ backgroundColor: hex }}
                      />
                    ),
                  )}
                </div>

                <p className="text-xs text-ink/80">
                  <strong>Tono:</strong> {kit.tone || "Estándar"}
                </p>
                {kit.forbiddenPhrases && (
                  <p className="text-xs text-muted">
                    <strong>Evitar:</strong> {kit.forbiddenPhrases}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
                <label className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-border bg-cream px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface">
                  <ImagePlus className="size-3.5" /> Logo
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) logoMutation.mutate({ brandId: kit.id, file });
                      e.target.value = "";
                    }}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => startEdit(kit)}
                  className="inline-flex items-center gap-1 rounded-full border border-border bg-cream px-3 py-1.5 text-xs font-medium text-ink hover:bg-surface"
                >
                  <Pencil className="size-3.5" /> Editar
                </button>
                <button
                  type="button"
                  disabled={deleteMutation.isPending}
                  onClick={() => deleteMutation.mutate(kit.id)}
                  className="ml-auto inline-flex items-center gap-1 rounded-full px-2.5 py-1.5 text-xs font-medium text-muted hover:bg-pink/40 hover:text-ink"
                  aria-label={`Eliminar ${kit.name}`}
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
