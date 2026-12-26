import { mediaUrl, type ImportAssetSummary } from "@/lib/api";

export const MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024;
export const VIDEO_EXT_RE = /\.(mp4|mov|m4v|webm|mkv|avi)$/i;

export interface PendingItem {
  key: string;
  name: string;
  subtitle?: string;
  size: number;
  tooLarge: boolean;
  file?: File;
}

export type PendingImportState =
  | {
      mode: "files";
      title: string;
      items: PendingItem[];
      ignoredCount: number;
    }
  | {
      mode: "folder";
      title: string;
      folderPath: string;
      recursive: boolean;
      truncated: boolean;
      items: PendingItem[];
      ignoredCount: number;
    };

export interface TrackedClip {
  id: string;
  originalName: string;
  size: number;
  status: "queued" | "processing" | "done" | "error";
  step: string;
  label: string;
  progress: number;
  title: string;
  tags: string[];
  thumbUrl: string | null;
  error: string | null;
}

export const STEP_LABELS: Record<string, string> = {
  saving: "Guardando archivo y huella",
  media: "Generando miniatura y 480p",
  scenes: "Cortando escenas y fotogramas",
  transcribe: "Transcribiendo audio",
  tagging: "Analizando escenas y etiquetas",
  indexing: "Indexando texto y búsqueda",
  done: "Listo",
  error: "Error al procesar",
};

export function toTrackedClip(a: ImportAssetSummary): TrackedClip {
  return {
    id: a.id,
    originalName: a.originalName,
    size: a.size,
    status: a.status,
    step: a.currentStep,
    label: STEP_LABELS[a.currentStep] ?? "Procesando...",
    progress: a.progress,
    title: a.title,
    tags: [],
    thumbUrl: mediaUrl(a.thumbUrl),
    error: a.errorMessage,
  };
}
