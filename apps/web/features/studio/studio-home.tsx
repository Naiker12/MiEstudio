"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowRight,
  Cloud,
  Film,
  LayoutTemplate,
  Loader2,
  Plus,
  Sparkles,
  Sun,
  X,
} from "lucide-react";

import {
  createProject,
  fetchAssets,
  fetchBrandKits,
  fetchProjects,
  mediaUrl,
  type AssetItem,
} from "@/lib/api";
import { spring } from "@/components/motion/presets";
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox";

const CARD_BG_CLASSES = ["bg-pink", "bg-lime", "bg-lavender/75", "bg-pink-strong/80"];

export function StudioHome() {
  const router = useRouter();
  const [idea, setIdea] = useState("");
  const [brandKitId, setBrandKitId] = useState("cafe-sol");
  const [styleName, setStyleName] = useState("Collage de recortes");
  const [attachedClip, setAttachedClip] = useState<AssetItem | null>(null);
  const [pickerOpen, setPickerOpen] = useState(false);

  const { data: brandData } = useQuery({
    queryKey: ["brand-kits"],
    queryFn: fetchBrandKits,
  });

  const { data: projectsData } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });

  const { data: libraryData } = useQuery({
    queryKey: ["assets-picker"],
    queryFn: () => fetchAssets({ limit: 12 }),
    enabled: pickerOpen,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createProject({
        idea: idea.trim() || "cómo manejo mi negocio con IA",
        brandKitId,
        format: "4:5",
        styleName,
        sourceAssetId: attachedClip?.id ?? null,
      }),
    onSuccess: (res) => {
      router.push(`/studio/${res.id}`);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Error al crear carrusel.");
    },
  });

  const brands = brandData?.items ?? [];
  const projects = projectsData?.items ?? [];

  return (
    <div className="space-y-8">
      {/* Bloque lima hero fiel a la maqueta */}
      <section className="rounded-panel bg-lime px-6 py-12 text-center sm:px-10 sm:py-14">
        <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-[2.65rem]">
          ¿Qué vamos a{" "}
          <span className="underline decoration-pink-strong decoration-[5px] underline-offset-[10px]">
            crear
          </span>{" "}
          hoy?
        </h1>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="mx-auto mt-8 flex max-w-2xl flex-wrap items-center gap-2 rounded-[2rem] border border-ink/10 bg-cream px-4 py-2.5 shadow-sm sm:flex-nowrap"
        >
          <input
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            placeholder="cómo manejo mi negocio con IA"
            className="min-w-[180px] flex-1 bg-transparent px-2 text-base text-ink placeholder:text-muted focus:outline-none"
          />

          {/* E1: Adjunto saltando dentro de la caja con resorte */}
          <AnimatePresence>
            {attachedClip && (
              <motion.span
                initial={{ opacity: 0, scale: 0.5 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.5 }}
                transition={spring}
                className="inline-flex max-w-[140px] items-center gap-1 rounded-full bg-pink px-2.5 py-1 text-xs font-medium text-ink"
              >
                <span className="truncate">{attachedClip.title}</span>
                <button
                  type="button"
                  onClick={() => setAttachedClip(null)}
                  aria-label="Quitar clip"
                >
                  <X className="size-3" />
                </button>
              </motion.span>
            )}
          </AnimatePresence>

          <button
            type="button"
            onClick={() => setPickerOpen(true)}
            title="Adjuntar un clip de tu biblioteca"
            className="grid size-9 shrink-0 place-items-center rounded-full border border-border bg-cream text-ink transition-colors hover:bg-surface"
          >
            <Plus className="size-4" />
          </button>

          <div className="w-36 shrink-0">
            <Combobox
              items={
                brands.length > 0
                  ? brands
                  : [
                      { id: "cafe-sol", name: "Café Sol", handle: "@cafesol", iconName: "sun", primaryColor: "#dfe600", secondaryColor: "#f2c1ea", accentColor: "#ad99d5", darkColor: "#2b2723" },
                      { id: "taller-nube", name: "Taller Nube", handle: "@tallernube", iconName: "cloud", primaryColor: "#dfe600", secondaryColor: "#e793cc", accentColor: "#9db4ee", darkColor: "#2b2723" },
                    ]
              }
              value={
                (brands.length > 0
                  ? brands
                  : [
                      { id: "cafe-sol", name: "Café Sol", handle: "@cafesol", iconName: "sun", primaryColor: "#dfe600", secondaryColor: "#f2c1ea", accentColor: "#ad99d5", darkColor: "#2b2723" },
                      { id: "taller-nube", name: "Taller Nube", handle: "@tallernube", iconName: "cloud", primaryColor: "#dfe600", secondaryColor: "#e793cc", accentColor: "#9db4ee", darkColor: "#2b2723" },
                    ]
                ).find((b) => b.id === brandKitId) ?? null
              }
              onValueChange={(next) => {
                if (next) setBrandKitId(next.id);
              }}
              itemToStringLabel={(b) => b.name}
              itemToStringValue={(b) => b.name}
              isItemEqualToValue={(a, b) => a.id === b.id}
            >
              <ComboboxInput
                aria-label="Marca"
                placeholder="Marca"
                wrapperClassName="rounded-full bg-card"
                className="h-9 py-1 pl-3 pr-8 text-xs"
              />
              <ComboboxContent>
                <ComboboxEmpty>Sin marcas.</ComboboxEmpty>
                <ComboboxList>
                  {(b) => (
                    <ComboboxItem key={b.id} value={b}>
                      <span className="inline-flex items-center gap-2 text-xs font-medium">
                        {b.id === "taller-nube" ? (
                          <Cloud className="size-3.5 text-indigo-500" />
                        ) : (
                          <Sun className="size-3.5 text-amber-500" />
                        )}
                        {b.name}
                      </span>
                    </ComboboxItem>
                  )}
                </ComboboxList>
              </ComboboxContent>
            </Combobox>
          </div>

          <button
            type="submit"
            disabled={createMutation.isPending}
            className="inline-flex shrink-0 items-center gap-2 rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.02] disabled:opacity-60"
          >
            {createMutation.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : null}
            Generar
          </button>
        </form>
      </section>

      {/* 3 tarjetas de modo */}
      <div className="grid gap-4 md:grid-cols-3">
        <button
          type="button"
          onClick={() => {
            setStyleName("Collage de recortes");
            setAttachedClip(null);
            toast.info("Modo: Desde cero (Collage de recortes).");
          }}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            styleName === "Collage de recortes" && !attachedClip
              ? "border-ink bg-pink/75"
              : "border-pink-strong/40 bg-pink/55"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-cream/85 text-ink">
            <Sparkles className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Desde cero</h2>
            <p className="text-xs text-ink/75">Empieza un lienzo en blanco</p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setPickerOpen(true)}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            attachedClip
              ? "border-ink bg-lavender/55"
              : "border-lavender/50 bg-lavender/35"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-cream/85 text-ink">
            <Film className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Reutilizar contenido</h2>
            <p className="text-xs text-ink/75">Convierte un video en carrusel</p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => {
            const next =
              styleName === "Editorial limpio" ? "Bloques pop" : "Editorial limpio";
            setStyleName(next);
            toast.info(`Plantilla seleccionada: ${next}`);
          }}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            styleName !== "Collage de recortes"
              ? "border-ink bg-card"
              : "border-border bg-card"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-surface text-ink">
            <LayoutTemplate className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Usar plantilla</h2>
            <p className="text-xs text-ink/75">{styleName}</p>
          </div>
        </button>
      </div>

      {/* Tus carruseles */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-bold tracking-tight text-ink">Tus carruseles</h2>
          {projects.length > 0 && (
            <span className="inline-flex items-center gap-1 text-sm text-muted">
              {projects.length} {projects.length === 1 ? "proyecto" : "proyectos"}
              <ArrowRight className="size-3.5" />
            </span>
          )}
        </div>

        {projects.length === 0 ? (
          <div className="rounded-panel border border-dashed border-border bg-card p-8 text-center text-sm text-muted">
            Escribe una idea arriba y pulsa <strong className="text-ink">Generar</strong> para crear tu primer carrusel renderizado en PNG.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {projects.map((proj, idx) => (
              <Link
                key={proj.id}
                href={`/studio/${proj.id}`}
                className="group space-y-2.5 focus:outline-none"
              >
                <div
                  className={`relative flex h-44 items-center justify-center gap-2 overflow-hidden rounded-panel p-4 transition-transform group-hover:-translate-y-1 ${
                    CARD_BG_CLASSES[idx % CARD_BG_CLASSES.length]
                  }`}
                >
                  {(proj.previewUrls && proj.previewUrls.length > 0
                    ? proj.previewUrls
                    : [null, null]
                  ).map((url, i) =>
                    url ? (
                      <img
                        key={url}
                        src={mediaUrl(url) ?? undefined}
                        alt=""
                        className="h-32 w-24 rounded-xl border border-cream/80 object-cover shadow-md transition-transform group-hover:scale-[1.03]"
                        style={{
                          transform: `rotate(${i === 0 ? -5 : i === 2 ? 5 : 0}deg)`,
                        }}
                      />
                    ) : (
                      <div
                        key={i}
                        className="h-28 w-20 rounded-xl bg-cream/75 shadow"
                      />
                    ),
                  )}
                </div>
                <div>
                  <p className="truncate text-sm font-semibold text-ink">
                    {proj.title}
                  </p>
                  <p className="text-xs text-muted">
                    {proj.slidesCount} diapositivas · {proj.brandKit?.name ?? "MiEstudio"}
                    {proj.status === "generating" ? " · Generando…" : ""}
                  </p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      {/* Selector de clip de biblioteca */}
      <AnimatePresence>
        {pickerOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[2px]"
            onClick={() => setPickerOpen(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="w-full max-w-2xl rounded-panel border border-border bg-cream p-6 shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-bold text-ink">Adjuntar clip de tu biblioteca</h3>
                <button
                  type="button"
                  onClick={() => setPickerOpen(false)}
                  className="grid size-8 place-items-center rounded-full bg-surface text-ink"
                >
                  <X className="size-4" />
                </button>
              </div>
              {!libraryData || libraryData.items.length === 0 ? (
                <p className="mt-4 text-sm text-muted">
                  Aún no hay videos en tu biblioteca. Puedes generar igual y añadiremos tarjetas gráficas limpias.
                </p>
              ) : (
                <div className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-4">
                  {libraryData.items.map((clip) => (
                    <button
                      key={clip.id}
                      type="button"
                      onClick={() => {
                        setAttachedClip(clip);
                        setPickerOpen(false);
                      }}
                      className="overflow-hidden rounded-xl border border-border bg-card text-left hover:border-ink"
                    >
                      <div className="aspect-[3/4] bg-surface">
                        {clip.thumbUrl && (
                          <img
                            src={mediaUrl(clip.thumbUrl) ?? undefined}
                            alt={clip.title}
                            className="h-full w-full object-cover"
                          />
                        )}
                      </div>
                      <p className="truncate p-2 text-xs font-medium text-ink">
                        {clip.title}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
