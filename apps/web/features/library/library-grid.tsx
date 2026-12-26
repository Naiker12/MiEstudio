"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useDraggable,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  Clapperboard,
  FolderPlus,
  Loader2,
  Plus,
  Search,
  Target,
  Upload,
} from "lucide-react";

import {
  addCollectionItems,
  createCollection,
  fetchAssets,
  fetchCollections,
  mediaUrl,
  patchAsset,
  type AssetItem,
  type CollectionSummary,
} from "@/lib/api";
import { list as listVariant, spring } from "@/components/motion/presets";
import { VideoCard } from "./video-card";

export function LibraryGrid() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [selectedTag, setSelectedTag] = useState("Todo");
  const [searchInput, setSearchInput] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [activeDragId, setActiveDragId] = useState<string | null>(null);
  const [newFolderName, setNewFolderName] = useState("");
  const [addingFolder, setAddingFolder] = useState(false);

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
  );

  const {
    data,
    isLoading,
    isError,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["assets", selectedTag],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      fetchAssets({ cursor: pageParam, limit: 24, tag: selectedTag }),
    getNextPageParam: (lastPage) => lastPage.nextCursor,
  });

  const { data: collectionsData } = useQuery({
    queryKey: ["collections"],
    queryFn: fetchCollections,
  });

  const favMutation = useMutation({
    mutationFn: (clip: AssetItem) =>
      patchAsset(clip.id, { isFavorite: !clip.isFavorite }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["assets"] });
    },
    onError: () => {
      toast.error("No se pudo actualizar favorito.");
    },
  });

  const pages = data?.pages ?? [];
  const allItems = pages.flatMap((p) => p.items);
  const availableTags = ["Todo", ...(pages[0]?.availableTags ?? [])];
  const manualFolders = collectionsData?.manual ?? [];

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const assignToFolder = async (folder: CollectionSummary, ids: string[]) => {
    if (ids.length === 0) return;
    try {
      const res = await addCollectionItems(folder.id, ids);
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      toast.success(
        res.message ??
          (res.added > 0
            ? `${res.added} ${res.added === 1 ? "clip añadido" : "clips añadidos"} a «${folder.name}».`
            : `Los clips ya estaban en «${folder.name}».`),
      );
      setSelectedIds([]);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo añadir a la colección.");
    }
  };

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newFolderName.trim();
    if (!name) return;
    try {
      const created = await createCollection(name);
      void queryClient.invalidateQueries({ queryKey: ["collections"] });
      if (selectedIds.length > 0) {
        await assignToFolder(created, selectedIds);
      }
      setNewFolderName("");
      setAddingFolder(false);
    } catch {
      toast.error("No se pudo crear la carpeta.");
    }
  };

  const handleDragStart = (event: DragStartEvent) => {
    const id = String(event.active.id);
    setActiveDragId(id);
    if (!selectedIds.includes(id)) {
      setSelectedIds([id]);
    }
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { over } = event;
    const idsToMove = activeDragId
      ? selectedIds.includes(activeDragId)
        ? selectedIds
        : [activeDragId]
      : selectedIds;
    setActiveDragId(null);

    if (over && String(over.id).startsWith("folder:")) {
      const folderId = String(over.id).replace("folder:", "");
      const target = manualFolders.find((f) => f.id === folderId);
      if (target) {
        void assignToFolder(target, idsToMove);
      }
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (!q) return;
    router.push(`/search?q=${encodeURIComponent(q)}`);
  };

  const draggedClips = allItems.filter((c) => selectedIds.includes(c.id)).slice(0, 4);

  return (
    <DndContext
      sensors={sensors}
      onDragStart={handleDragStart}
      onDragEnd={handleDragEnd}
      onDragCancel={() => setActiveDragId(null)}
    >
      <div className="space-y-6 pb-28">
        <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-ink">Biblioteca</h1>
            <p className="mt-1 text-sm text-muted">
              {pages[0]?.total
                ? `${pages[0].total} ${pages[0].total === 1 ? "clip importado" : "clips importados"} en tu biblioteca local.`
                : "Todos tus videos subidos y escenas analizadas."}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <form
              onSubmit={handleSearchSubmit}
              className="flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm text-ink focus-within:border-ink"
            >
              <Search className="size-4 text-muted" />
              <input
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Describe la toma que necesitas"
                className="w-56 bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none"
              />
            </form>
            <Link
              href="/import"
              className="inline-flex items-center gap-1.5 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
            >
              <Plus className="size-4" />
              Importar
            </Link>
          </div>
        </header>

        {/* Píldoras de filtro */}
        <div className="flex flex-wrap items-center gap-2">
          {availableTags.map((tag) => {
            const active = selectedTag === tag;
            return (
              <button
                key={tag}
                type="button"
                onClick={() => setSelectedTag(tag)}
                className={`rounded-full px-4 py-1.5 text-sm font-medium transition-colors ${
                  active
                    ? "bg-ink text-cream"
                    : "border border-border bg-card text-ink/80 hover:bg-surface"
                }`}
              >
                {tag}
              </button>
            );
          })}
        </div>

        {isLoading ? (
          <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
            <Loader2 className="size-4 animate-spin" />
            Cargando biblioteca…
          </div>
        ) : isError ? (
          <div className="rounded-panel border border-pink-strong/60 bg-pink/30 p-8 text-sm text-ink">
            No pudimos cargar tu biblioteca ahora mismo. Verifica que MiEstudio esté encendido.
          </div>
        ) : allItems.length === 0 ? (
          <div className="flex min-h-[340px] flex-col items-center justify-center rounded-panel border border-dashed border-border bg-card p-10 text-center">
            <div className="grid size-16 place-items-center rounded-2xl bg-pink/45 text-ink">
              <Clapperboard className="size-7" />
            </div>
            <h2 className="mt-4 text-xl font-semibold text-ink">Aún no hay clips aquí</h2>
            <p className="mt-1.5 max-w-md text-sm text-muted">
              Importa tus primeros videos para ver miniaturas reales, vista previa 480p y organizar en colecciones.
            </p>
            <Link
              href="/import"
              className="mt-5 inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream"
            >
              <Upload className="size-4" />
              Importar videos
            </Link>
          </div>
        ) : (
          <>
            <motion.div
              key={selectedTag}
              variants={listVariant}
              initial="hidden"
              animate="show"
              className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6"
            >
              {allItems.map((clip) => (
                <DraggableCardWrapper
                  key={clip.id}
                  id={clip.id}
                  dimmed={Boolean(activeDragId && selectedIds.includes(clip.id))}
                >
                  <VideoCard
                    clip={clip}
                    selected={selectedIds.includes(clip.id)}
                    onToggleSelect={toggleSelect}
                    onToggleFavorite={(target) => favMutation.mutate(target)}
                  />
                </DraggableCardWrapper>
              ))}
            </motion.div>

            {hasNextPage && (
              <div className="flex justify-center pt-2">
                <button
                  type="button"
                  onClick={() => void fetchNextPage()}
                  disabled={isFetchingNextPage}
                  className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-5 py-2.5 text-sm font-medium text-ink hover:bg-surface disabled:opacity-60"
                >
                  {isFetchingNextPage ? <Loader2 className="size-4 animate-spin" /> : null}
                  Cargar más clips
                </button>
              </div>
            )}
          </>
        )}
      </div>

      {/* B1: Mazo real en abanico siguiendo el cursor durante el arrastre */}
      <DragOverlay>
        {activeDragId ? (
          <div className="pointer-events-none relative h-28 w-36">
            {draggedClips.map((c, idx) => (
              <div
                key={c.id}
                style={{
                  transform: `translate(${(idx - 1) * 16}px, ${idx === 1 ? -4 : 4}px) rotate(${(idx - 1.5) * 9}deg)`,
                }}
                className="absolute left-1/2 top-1/2 -ml-9 -mt-12 h-24 w-[70px] overflow-hidden rounded-xl border-2 border-cream bg-ink shadow-xl"
              >
                {c.thumbUrl && (
                  <img
                    src={mediaUrl(c.thumbUrl) ?? undefined}
                    alt=""
                    className="h-full w-full object-cover"
                  />
                )}
              </div>
            ))}
          </div>
        ) : null}
      </DragOverlay>

      {/* B13 + B14: Bandeja flotante de carpetas lima que sube al seleccionar */}
      <AnimatePresence>
        {selectedIds.length > 0 && (
          <motion.div
            initial={{ y: "120%", opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: "120%", opacity: 0 }}
            transition={spring}
            className="fixed inset-x-4 bottom-5 z-40 mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 rounded-panel border border-border bg-cream/95 px-5 py-3.5 shadow-2xl backdrop-blur-md lg:left-[252px]"
          >
            <div className="flex items-center gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-sm font-bold text-ink">
                    {selectedIds.length} seleccionados
                  </span>
                  <motion.span
                    key={selectedIds.length}
                    initial={{ scale: 1.35 }}
                    animate={{ scale: 1 }}
                    className="grid size-6 place-items-center rounded-full bg-ink font-mono text-xs font-semibold text-cream"
                  >
                    {selectedIds.length}
                  </motion.span>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedIds([])}
                  className="text-xs text-muted hover:text-ink"
                >
                  Limpiar selección
                </button>
              </div>

              {addingFolder ? (
                <form
                  onSubmit={(e) => void handleCreateFolder(e)}
                  className="flex items-center gap-1.5"
                >
                  <input
                    autoFocus
                    value={newFolderName}
                    onChange={(e) => setNewFolderName(e.target.value)}
                    placeholder="Nombre carpeta"
                    className="w-36 rounded-full border border-border bg-card px-3 py-1.5 text-xs text-ink focus:border-ink focus:outline-none"
                  />
                  <button
                    type="submit"
                    className="rounded-full bg-ink px-3 py-1.5 text-xs font-medium text-cream"
                  >
                    Crear
                  </button>
                </form>
              ) : (
                <button
                  type="button"
                  onClick={() => setAddingFolder(true)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream hover:opacity-90"
                >
                  <FolderPlus className="size-3.5" />
                  Carpeta
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              {manualFolders.slice(0, 4).map((folder) => (
                <DroppableFolderPill
                  key={folder.id}
                  folder={folder}
                  onClick={() => void assignToFolder(folder, selectedIds)}
                />
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </DndContext>
  );
}

function DraggableCardWrapper({
  id,
  dimmed,
  children,
}: {
  id: string;
  dimmed: boolean;
  children: React.ReactNode;
}) {
  const { attributes, listeners, setNodeRef } = useDraggable({ id });
  return (
    <div
      ref={setNodeRef}
      {...attributes}
      {...listeners}
      className={`transition-opacity duration-200 ${dimmed ? "opacity-40" : "opacity-100"}`}
    >
      {children}
    </div>
  );
}

function DroppableFolderPill({
  folder,
  onClick,
}: {
  folder: CollectionSummary;
  onClick: () => void;
}) {
  const { isOver, setNodeRef } = useDroppable({ id: `folder:${folder.id}` });
  return (
    <button
      ref={setNodeRef}
      type="button"
      onClick={onClick}
      className={`relative flex min-w-[122px] flex-col items-center justify-end rounded-2xl px-4 pb-2.5 pt-5 transition-all duration-200 ${
        isOver
          ? "scale-105 bg-lime outline-2 outline-dashed outline-pink-strong"
          : "bg-lime hover:-translate-y-0.5"
      }`}
    >
      {/* Fotos asomando */}
      <div className="pointer-events-none absolute -top-2 flex items-center justify-center gap-1">
        {folder.previewUrls.slice(0, 3).map((url, idx) => (
          <img
            key={url}
            src={mediaUrl(url) ?? undefined}
            alt=""
            className="h-7 w-7 rounded-md border border-cream object-cover shadow-sm"
            style={{ transform: `rotate(${(idx - 1) * 8}deg)` }}
          />
        ))}
      </div>
      {isOver && (
        <span className="absolute -top-3 inline-flex items-center gap-1 rounded-full bg-pink px-2 py-0.5 text-[10px] font-semibold text-ink shadow">
          <Target className="size-3" /> Soltar aquí
        </span>
      )}
      <span className="text-xs font-bold text-ink">{folder.name}</span>
    </button>
  );
}
