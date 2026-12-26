"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useDropzone } from "react-dropzone";
import { AnimatePresence } from "motion/react";
import { toast } from "sonner";

import {
  fetchImportJob,
  fetchRecentImports,
  importFromLocalFolder,
  mediaUrl,
  pickLocalFolder,
  scanLocalFolder,
  uploadVideos,
  type ImportJobResponse,
} from "@/lib/api";
import { subscribeJobEvents, type JobEvent } from "@/lib/events";
import { FileDeckPreview } from "@/components/motion/file-deck";
import {
  MAX_FILE_BYTES,
  STEP_LABELS,
  VIDEO_EXT_RE,
  toTrackedClip,
  type PendingImportState,
  type PendingItem,
  type TrackedClip,
} from "./types";
import { DropZonePanel } from "./components/drop-zone-panel";
import { AnalysisPanel } from "./components/analysis-panel";
import { PendingImportDialog } from "./components/pending-import-dialog";

export function ImportWorkspace() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [clips, setClips] = useState<TrackedClip[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [isPickingFolder, setIsPickingFolder] = useState(false);
  const [pending, setPending] = useState<PendingImportState | null>(null);
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [folderPathInput, setFolderPathInput] = useState("");
  const [showPathEntry, setShowPathEntry] = useState(false);
  const [cursorPos, setCursorPos] = useState<{ x: number; y: number } | null>(null);
  const [dragCount, setDragCount] = useState(1);

  const lastSeqRef = useRef(0);
  const eventSourceRef = useRef<EventSource | null>(null);
  const fallbackToastShownRef = useRef(false);

  const applyEvent = useCallback((evt: JobEvent) => {
    lastSeqRef.current = Math.max(lastSeqRef.current, evt.seq);
    if (evt.type === "ai.fallback") {
      if (!fallbackToastShownRef.current) {
        fallbackToastShownRef.current = true;
        toast.warning(
          String(
            evt.message ??
              "No se pudo usar la IA visual. Se usaron etiquetas básicas.",
          ),
        );
      }
      return;
    }
    const assetId = evt.assetId;
    if (!assetId) return;

    setClips((prev) =>
      prev.map((clip) => {
        if (clip.id !== assetId) return clip;
        switch (evt.type) {
          case "asset.queued":
            return {
              ...clip,
              status: "queued",
              step: "saving",
              label: STEP_LABELS.saving,
              progress: Math.max(clip.progress, evt.value ?? 0.05),
            };
          case "asset.progress":
            return {
              ...clip,
              status: "processing",
              step: evt.step ?? clip.step,
              label: evt.label ?? STEP_LABELS[evt.step ?? ""] ?? clip.label,
              progress: Math.max(clip.progress, evt.value ?? clip.progress),
            };
          case "asset.thumb":
            return { ...clip, thumbUrl: mediaUrl(evt.thumbUrl) ?? clip.thumbUrl };
          case "asset.title":
            return { ...clip, title: evt.text ?? clip.title };
          case "asset.tag":
            if (!evt.tag || clip.tags.includes(evt.tag)) return clip;
            return { ...clip, tags: [...clip.tags, evt.tag] };
          case "asset.done":
            return {
              ...clip,
              status: "done",
              step: "done",
              label: "Listo",
              progress: 1,
              thumbUrl: mediaUrl(evt.thumbUrl) ?? clip.thumbUrl,
            };
          case "asset.error":
            return {
              ...clip,
              status: "error",
              step: "error",
              label: "Error",
              error: evt.error ?? "No se pudo procesar este video.",
            };
          default:
            return clip;
        }
      }),
    );
  }, []);

  const connectStream = useCallback(
    (targetJobId: string, startSeq = 0) => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      lastSeqRef.current = startSeq;
      fallbackToastShownRef.current = false;
      const source = subscribeJobEvents(
        targetJobId,
        startSeq,
        (evt) => {
          applyEvent(evt);
          if (evt.type === "job.done") {
            source.close();
            if (eventSourceRef.current === source) eventSourceRef.current = null;
          }
        },
        () => {},
      );
      eventSourceRef.current = source;
    },
    [applyEvent],
  );

  useEffect(() => {
    return () => {
      eventSourceRef.current?.close();
    };
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const recent = await fetchRecentImports();
        const latest = recent.items[0];
        if (!latest || !active) return;
        if (latest.status === "running" || latest.status === "pending") {
          const detail = await fetchImportJob(latest.jobId);
          if (!active) return;
          setJobId(detail.jobId);
          setClips(detail.assets.map(toTrackedClip));
          connectStream(detail.jobId, 0);
        }
      } catch {}
    })();
    return () => {
      active = false;
    };
  }, [connectStream]);

  const applyImportResponse = useCallback(
    (response: ImportJobResponse) => {
      setJobId(response.jobId);
      setClips(response.assets.map(toTrackedClip));
      connectStream(response.jobId, 0);
      toast.success(
        response.message ??
          (response.total === 1
            ? "1 video importado. Iniciando análisis…"
            : `${response.total} videos importados. Iniciando análisis…`),
      );
    },
    [connectStream],
  );

  const uploadBatch = useCallback(
    async (videoFiles: File[]) => {
      setIsUploading(true);
      try {
        const response = await uploadVideos(videoFiles);
        applyImportResponse(response);
      } catch (err) {
        toast.error(err instanceof Error ? err.message : "Error al subir videos.");
      } finally {
        setIsUploading(false);
      }
    },
    [applyImportResponse],
  );

  const handleFiles = useCallback(
    async (incoming: File[]) => {
      if (incoming.length === 0) return;

      const validItems: PendingItem[] = [];
      let ignoredCount = 0;

      incoming.forEach((f, idx) => {
        const isVideo = f.type.startsWith("video/") || VIDEO_EXT_RE.test(f.name);
        if (!isVideo) {
          ignoredCount += 1;
          return;
        }
        validItems.push({
          key: `${f.name}-${f.size}-${f.lastModified}-${idx}`,
          name: f.name,
          size: f.size,
          tooLarge: f.size > MAX_FILE_BYTES,
          file: f,
        });
      });

      if (validItems.length === 0) {
        toast.error("No se encontraron videos válidos (MP4, MOV, WEBM, MKV, M4V o AVI).");
        return;
      }

      if (validItems.length === 1 && ignoredCount === 0 && !validItems[0].tooLarge) {
        await uploadBatch([validItems[0].file!]);
        return;
      }

      setPending({
        mode: "files",
        title: "Revisar videos antes de importar",
        items: validItems,
        ignoredCount,
      });
      setSelectedKeys(new Set(validItems.filter((it) => !it.tooLarge).map((it) => it.key)));
    },
    [uploadBatch],
  );

  const scanAndPreviewFolder = useCallback(async (folderPath: string, recursive: boolean) => {
    setIsPickingFolder(true);
    try {
      const scan = await scanLocalFolder(folderPath, recursive);
      const items: PendingItem[] = scan.videos.map((v) => ({
        key: v.relativePath,
        name: v.name,
        subtitle: v.relativePath !== v.name ? v.relativePath : undefined,
        size: v.size,
        tooLarge: v.tooLarge,
      }));
      setFolderPathInput(scan.folderPath);
      setShowPathEntry(false);
      setPending({
        mode: "folder",
        title: `Carpeta: ${scan.folderName}`,
        folderPath: scan.folderPath,
        recursive: scan.recursive,
        truncated: scan.truncated,
        items,
        ignoredCount: scan.ignoredCount,
      });
      setSelectedKeys(new Set(items.filter((it) => !it.tooLarge).map((it) => it.key)));
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No pudimos leer esa carpeta.");
    } finally {
      setIsPickingFolder(false);
    }
  }, []);

  const handleOpenFolderPicker = useCallback(async () => {
    setIsPickingFolder(true);
    try {
      const picked = await pickLocalFolder();
      if (picked.cancelled || !picked.folderPath) return;
      await scanAndPreviewFolder(picked.folderPath, true);
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : "No se pudo abrir el selector nativo. Puedes pegar la ruta manualmente.",
      );
      setShowPathEntry(true);
      setPending({
        mode: "folder",
        title: "Importar desde carpeta local",
        folderPath: folderPathInput,
        recursive: true,
        truncated: false,
        items: [],
        ignoredCount: 0,
      });
      setSelectedKeys(new Set());
    } finally {
      setIsPickingFolder(false);
    }
  }, [folderPathInput, scanAndPreviewFolder]);

  const handleConfirmPending = useCallback(async () => {
    if (!pending) return;
    const chosen = pending.items.filter((it) => !it.tooLarge && selectedKeys.has(it.key));
    if (chosen.length === 0) {
      toast.error("Selecciona al menos un video para importar.");
      return;
    }

    setIsUploading(true);
    try {
      if (pending.mode === "files") {
        const files = chosen.map((it) => it.file).filter((f): f is File => Boolean(f));
        const response = await uploadVideos(files);
        setPending(null);
        applyImportResponse(response);
      } else {
        const response = await importFromLocalFolder(
          pending.folderPath,
          chosen.map((it) => it.key),
        );
        setPending(null);
        applyImportResponse(response);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudieron importar los videos.");
    } finally {
      setIsUploading(false);
    }
  }, [pending, selectedKeys, applyImportResponse]);

  const toggleItem = useCallback((key: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const validPendingItems = useMemo(
    () => (pending?.items ?? []).filter((it) => !it.tooLarge),
    [pending],
  );
  const selectedPendingItems = useMemo(
    () => validPendingItems.filter((it) => selectedKeys.has(it.key)),
    [validPendingItems, selectedKeys],
  );
  const selectedPendingBytes = useMemo(
    () => selectedPendingItems.reduce((acc, it) => acc + it.size, 0),
    [selectedPendingItems],
  );
  const allSelected =
    validPendingItems.length > 0 && selectedPendingItems.length === validPendingItems.length;

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    onDrop: (accepted) => {
      setCursorPos(null);
      void handleFiles(accepted);
    },
    onDragEnter: (event) => {
      setDragCount(event.dataTransfer?.items?.length || 1);
    },
    onDragOver: (event) => {
      setCursorPos({ x: event.clientX, y: event.clientY });
    },
    onDragLeave: () => {
      setCursorPos(null);
    },
    accept: {
      "video/*": [".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"],
    },
    noClick: false,
    multiple: true,
  });

  const hasSession = jobId !== null || clips.length > 0;
  const totalCount = clips.length;
  const doneCount = clips.filter((c) => c.status === "done").length;
  const errorCount = clips.filter((c) => c.status === "error").length;
  const finishedAll = totalCount > 0 && doneCount + errorCount === totalCount;
  const totalBytes = useMemo(() => clips.reduce((acc, c) => acc + c.size, 0), [clips]);
  const leadFileLabel =
    clips.length === 1 ? clips[0].originalName : `${clips.length} archivos de video`;

  return (
    <div className="space-y-6">
      <AnimatePresence>
        {isDragActive && cursorPos && (
          <FileDeckPreview count={dragCount} x={cursorPos.x} y={cursorPos.y} />
        )}
      </AnimatePresence>

      <header>
        <h1 className="text-3xl font-bold tracking-tight text-ink">Importar videos</h1>
        <p className="mt-1 text-sm text-muted">
          Sube tus grabaciones para generar miniaturas, copias 480p, escenas y etiquetas editables.
        </p>
      </header>

      <div
        className={`grid gap-6 ${
          hasSession ? "lg:grid-cols-[290px_1fr]" : "lg:grid-cols-[1.65fr_1fr]"
        }`}
      >
        <DropZonePanel
          rootProps={getRootProps()}
          inputProps={getInputProps()}
          isDragActive={isDragActive}
          hasSession={hasSession}
          leadFileLabel={leadFileLabel}
          totalBytes={totalBytes}
          isUploading={isUploading}
          isPickingFolder={isPickingFolder}
          onOpenFiles={open}
          onOpenFolderPicker={() => void handleOpenFolderPicker()}
        />
        <AnalysisPanel
          hasSession={hasSession}
          clips={clips}
          doneCount={doneCount}
          errorCount={errorCount}
          totalCount={totalCount}
          finishedAll={finishedAll}
        />
      </div>

      <PendingImportDialog
        pending={pending}
        selectedKeys={selectedKeys}
        validPendingItems={validPendingItems}
        selectedPendingItems={selectedPendingItems}
        selectedPendingBytes={selectedPendingBytes}
        allSelected={allSelected}
        folderPathInput={folderPathInput}
        showPathEntry={showPathEntry}
        isUploading={isUploading}
        isPickingFolder={isPickingFolder}
        onClose={() => {
          setPending(null);
          setShowPathEntry(false);
        }}
        onToggleShowPath={() => setShowPathEntry((v) => !v)}
        onFolderPathInputChange={setFolderPathInput}
        onOpenFolderPicker={() => void handleOpenFolderPicker()}
        onScanFolder={(fp, rec) => void scanAndPreviewFolder(fp, rec)}
        onToggleItem={toggleItem}
        onToggleAll={() => {
          if (allSelected) setSelectedKeys(new Set());
          else setSelectedKeys(new Set(validPendingItems.map((it) => it.key)));
        }}
        onConfirm={() => void handleConfirmPending()}
      />
    </div>
  );
}
