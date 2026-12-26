"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Folder, Loader2, Pencil, Plus, Sparkles, Trash2, X } from "lucide-react";

import {
  createCollection,
  deleteCollection,
  fetchCollections,
  mediaUrl,
  renameCollection,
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

  const renameMutation = useMutation({
    mutationFn: ({ id, name }: { id: string; name: string }) => renameCollection(id, name),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      toast.success(res.message ?? "Colección renombrada.");
    },
    onError: (err) =>
      toast.error(err instanceof Error ? err.message : "No se pudo renombrar."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteCollection(id),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      toast.success(res.message ?? "Colección eliminada.");
    },
    onError: (err) =>
      toast.error(err instanceof Error ? err.message : "No se pudo eliminar."),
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
                <FolderCard
                  key={col.id}
                  collection={col}
                  tone="lime"
                  onRename={(name) => renameMutation.mutate({ id: col.id, name })}
                  onDelete={() => deleteMutation.mutate(col.id)}
                />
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
  onRename,
  onDelete,
}: {
  collection: CollectionSummary;
  tone: "lime" | "pink";
  onRename?: (name: string) => void;
  onDelete?: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(collection.name);
  const isLime = tone === "lime";
  const tabBg = isLime ? "bg-lime" : "bg-pink";
  const bodyBg = isLime ? "bg-lime" : "bg-pink";

  return (
    <div className="group relative">
      <Link
        href={`/collections/${encodeURIComponent(collection.id)}`}
        className="block focus:outline-none"
      >
        <div className={`ml-0 h-3.5 w-24 rounded-t-xl ${tabBg}`} />
        <div
          className={`relative overflow-hidden rounded-b-3xl rounded-tr-3xl p-4 shadow-sm transition-transform duration-200 group-hover:-translate-y-1 ${bodyBg}`}
        >
          <div className="flex h-36 items-center justify-center gap-1.5">
            {collection.previewUrls.length > 0 ? (
              collection.previewUrls.slice(0, 3).map((url, idx) => (
                <img
                  key={`${url}-${idx}`}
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

          <div className="mt-3.5 pr-14">
            <p className="truncate text-base font-bold text-ink">{collection.name}</p>
            <p className="text-xs font-medium text-ink/75">
              {collection.itemsCount} {collection.itemsCount === 1 ? "clip" : "clips"} ·{" "}
              {isLime ? "Manual" : "Automática por etiqueta"}
            </p>
          </div>
        </div>
      </Link>

      {isLime && onRename && onDelete && (
        <div className="absolute bottom-4 right-3 flex items-center gap-1">
          <button
            type="button"
            title="Renombrar colección"
            onClick={(e) => {
              e.preventDefault();
              setDraft(collection.name);
              setEditing((v) => !v);
            }}
            className="grid size-7 place-items-center rounded-full bg-cream/85 text-ink hover:bg-cream"
          >
            <Pencil className="size-3.5" />
          </button>
          <button
            type="button"
            title="Eliminar colección"
            onClick={(e) => {
              e.preventDefault();
              onDelete();
            }}
            className="grid size-7 place-items-center rounded-full bg-cream/85 text-ink hover:bg-pink"
          >
            <Trash2 className="size-3.5" />
          </button>
        </div>
      )}

      {editing && onRename && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.trim() && draft.trim() !== collection.name) {
              onRename(draft.trim());
            }
            setEditing(false);
          }}
          className="mt-2 flex items-center gap-1.5"
        >
          <input
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="min-w-0 flex-1 rounded-full border border-border bg-card px-3 py-1 text-xs text-ink focus:border-ink focus:outline-none"
          />
          <button
            type="submit"
            className="rounded-full bg-ink px-3 py-1 text-xs font-medium text-cream"
          >
            OK
          </button>
        </form>
      )}
    </div>
  );
}
