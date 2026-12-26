"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Folder, Loader2, Plus, Sparkles, X } from "lucide-react";

import {
  createCollection,
  fetchCollections,
  mediaUrl,
  type CollectionSummary,
} from "@/lib/api";

export function CollectionsView() {
  const queryClient = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");

  const { data, isLoading } = useQuery({
    queryKey: ["collections"],
    queryFn: fetchCollections,
  });

  const createMutation = useMutation({
    mutationFn: (name: string) => createCollection(name),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      setNewName("");
      setCreating(false);
      toast.success("Colección creada.");
    },
    onError: () => toast.error("No se pudo crear la colección."),
  });

  const manual = data?.manual ?? [];
  const smart = data?.smart ?? [];

  return (
    <div className="space-y-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-ink">Colecciones</h1>
          <p className="mt-1 text-sm text-muted">
            Organiza tus videos y clips en carpetas manuales o inteligentes por etiquetas.
          </p>
        </div>

        {creating ? (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (newName.trim()) createMutation.mutate(newName.trim());
            }}
            className="flex items-center gap-2"
          >
            <input
              autoFocus
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Ej: Campañas verano"
              className="rounded-full border border-border bg-card px-4 py-2 text-sm text-ink focus:border-ink focus:outline-none"
            />
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="rounded-full bg-lime px-4 py-2 text-sm font-semibold text-ink"
            >
              Crear
            </button>
            <button
              type="button"
              onClick={() => setCreating(false)}
              className="grid size-9 place-items-center rounded-full bg-surface text-ink"
            >
              <X className="size-4" />
            </button>
          </form>
        ) : (
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="inline-flex items-center gap-2 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
          >
            <Plus className="size-4" />
            Nueva colección
          </button>
        )}
      </header>

      {isLoading ? (
        <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" /> Cargando colecciones…
        </div>
      ) : (
        <>
          {/* Tuyas (carpetas lima) */}
          <section className="space-y-4">
            <div className="flex items-center gap-2.5">
              <h2 className="text-xl font-bold text-ink">Tuyas</h2>
              <span className="rounded-full bg-surface px-2.5 py-0.5 font-mono text-xs font-semibold text-ink">
                {manual.length}
              </span>
            </div>

            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {manual.map((col) => (
                <FolderCard key={col.id} collection={col} tone="lime" />
              ))}
            </div>
          </section>

          {/* Automáticas por etiquetas (carpetas rosa) */}
          <section className="space-y-4">
            <div>
              <h2 className="inline-flex items-center gap-2 text-xl font-bold text-ink">
                Creadas con tus etiquetas
                <Sparkles className="size-4 text-ink/70" />
              </h2>
              <p className="text-sm text-muted">
                Organizadas automáticamente por etiquetas de tus clips
              </p>
            </div>

            {smart.length === 0 ? (
              <div className="rounded-panel border border-dashed border-border bg-card p-8 text-center text-sm text-muted">
                Importa videos en tu biblioteca para generar carpetas inteligentes automáticamente.
              </div>
            ) : (
              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
                {smart.map((col) => (
                  <FolderCard key={col.id} collection={col} tone="pink" />
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function FolderCard({
  collection,
  tone,
}: {
  collection: CollectionSummary;
  tone: "lime" | "pink";
}) {
  const isLime = tone === "lime";
  const tabBg = isLime ? "bg-lime" : "bg-pink";
  const bodyBg = isLime ? "bg-lime" : "bg-pink";

  return (
    <Link
      href={`/collections/${encodeURIComponent(collection.id)}`}
      className="group block focus:outline-none"
    >
      {/* Pestaña de carpeta */}
      <div className={`ml-0 h-3.5 w-24 rounded-t-xl ${tabBg}`} />
      <div
        className={`relative overflow-hidden rounded-b-3xl rounded-tr-3xl p-4 shadow-sm transition-transform duration-200 group-hover:-translate-y-1 ${bodyBg}`}
      >
        {/* 3 fotos asomando */}
        <div className="flex h-36 items-center justify-center gap-1.5">
          {collection.previewUrls.length > 0 ? (
            collection.previewUrls.slice(0, 3).map((url, idx) => (
              <img
                key={url}
                src={mediaUrl(url) ?? undefined}
                alt=""
                className="h-full w-1/3 rounded-xl border-2 border-cream/85 object-cover shadow-sm transition-transform duration-200 group-hover:scale-[1.03]"
                style={{
                  transform: `rotate(${idx === 0 ? -3 : idx === 2 ? 3 : 0}deg)`,
                }}
              />
            ))
          ) : (
            <div className="flex h-full w-full items-center justify-center rounded-2xl bg-cream/55 text-ink/50">
              <Folder className="size-8" />
            </div>
          )}
        </div>

        <div className="mt-3.5">
          <p className="truncate text-base font-bold text-ink">{collection.name}</p>
          <p className="text-xs font-medium text-ink/75">
            {collection.itemsCount} {collection.itemsCount === 1 ? "clip" : "clips"} ·{" "}
            {isLime ? "Manual" : "Automática por etiqueta"}
          </p>
        </div>
      </div>
    </Link>
  );
}
