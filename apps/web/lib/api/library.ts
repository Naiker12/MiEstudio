import { API_BASE_URL, readBackendError } from "./client";

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  stage: number;
  database: {
    ok: boolean;
    sqlite_version: string;
    sqlite_vec_version: string;
    journal_mode: string;
    foreign_keys: boolean;
    db_path: string;
    virtual_tables_ready: boolean;
    tables: string[];
  };
  ffmpeg: {
    available: boolean;
    version: string | null;
    path: string | null;
  };
  redis: {
    available: boolean;
    url: string;
    error?: string;
  };
  providers: {
    profile: string;
    capabilities: Record<string, { primary?: string; fallback?: string }>;
    privacy: {
      allow_cloud_for_video_frames: boolean;
    };
  };
}

export interface AssetTag {
  name: string;
  category: string;
  source: "ai" | "user";
  score: number;
}

export interface SceneItem {
  id: number;
  sceneIndex: number;
  startS: number;
  endS: number;
  thumbUrl: string | null;
  frames: string[];
  phash: string | null;
  transcript: string;
  qualityScore?: number | null;
  bestFrame?: string | null;
  focusX?: number;
  focusY?: number;
}

export interface AssetItem {
  id: string;
  jobId: string | null;
  originalName: string;
  title: string;
  description: string;
  status: "queued" | "processing" | "done" | "error";
  currentStep: string;
  progress: number;
  duration: number;
  width: number;
  height: number;
  orientation?: "vertical" | "horizontal" | "square" | "unknown";
  size: number;
  sha256?: string;
  thumbUrl: string | null;
  proxyUrl: string | null;
  originalUrl?: string | null;
  usedCount: number;
  isFavorite: boolean;
  bestQualityScore?: number | null;
  errorMessage: string | null;
  tags: AssetTag[];
  scenesCount: number;
  scenes?: SceneItem[];
  score?: number;
  createdAt: string | null;
}

export interface SearchResponse {
  query: string;
  searchMode: "hybrid" | "fts+tags";
  timingMs: number;
  total: number;
  results: AssetItem[];
}

export interface ChipsResponse {
  query: string;
  chips: string[];
}

export interface SimilarResponse {
  assetId: string;
  mode: string;
  items: AssetItem[];
}

export interface ImportAssetSummary {
  id: string;
  jobId: string | null;
  originalName: string;
  title: string;
  description: string;
  status: "queued" | "processing" | "done" | "error";
  currentStep: string;
  progress: number;
  duration: number;
  width: number;
  height: number;
  size: number;
  thumbUrl: string | null;
  proxyUrl: string | null;
  errorMessage: string | null;
  usedCount: number;
  isFavorite: boolean;
  createdAt: string | null;
}

export interface ImportJobResponse {
  jobId: string;
  status: "pending" | "running" | "done" | "partial" | "error";
  progress?: number;
  total: number;
  done?: number;
  failed?: number;
  sequence?: number;
  assets: ImportAssetSummary[];
  message?: string;
}

export interface ImportListItem {
  jobId: string;
  status: string;
  progress: number;
  total: number;
  done: number;
  failed: number;
  sequence: number;
  createdAt: string | null;
}

export interface AssetsPageResponse {
  items: AssetItem[];
  nextCursor: string | null;
  total: number;
  availableTags: string[];
}

export interface FolderVideoCandidate {
  relativePath: string;
  name: string;
  size: number;
  ext: string;
  tooLarge: boolean;
}

export interface FolderScanResponse {
  folderPath: string;
  folderName: string;
  recursive: boolean;
  videos: FolderVideoCandidate[];
  videoCount: number;
  ignoredCount: number;
  totalBytes: number;
  truncated: boolean;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos comprobar el estado del estudio."));
  }
  return res.json() as Promise<HealthResponse>;
}

export async function uploadVideos(files: File[]): Promise<ImportJobResponse> {
  const form = new FormData();
  for (const file of files) {
    form.append("files", file, file.name);
  }
  const res = await fetch(`${API_BASE_URL}/imports`, { method: "POST", body: form });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos subir los videos. Inténtalo de nuevo."));
  }
  return res.json() as Promise<ImportJobResponse>;
}

export interface FolderEntryItem {
  name: string;
  path: string;
}

export interface FolderBrowseResponse {
  currentPath: string;
  parentPath: string | null;
  shortcuts: FolderEntryItem[];
  drives: FolderEntryItem[];
  folders: FolderEntryItem[];
  videoCountHere: number;
  ignoredCountHere: number;
}

export async function browseLocalFolder(path = ""): Promise<FolderBrowseResponse> {
  const qs = path ? `?path=${encodeURIComponent(path)}` : "";
  const res = await fetch(`${API_BASE_URL}/imports/folder/browse${qs}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos abrir esa carpeta."));
  }
  return res.json() as Promise<FolderBrowseResponse>;
}

export async function pickLocalFolder(): Promise<{
  cancelled: boolean;
  folderPath: string | null;
}> {
  const res = await fetch(`${API_BASE_URL}/imports/folder/pick`, { method: "POST" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo abrir el selector de carpetas."));
  }
  return res.json() as Promise<{ cancelled: boolean; folderPath: string | null }>;
}

export async function scanLocalFolder(
  folderPath: string,
  recursive = true,
): Promise<FolderScanResponse> {
  const res = await fetch(`${API_BASE_URL}/imports/folder/scan`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folderPath, recursive }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos leer esa carpeta."));
  }
  return res.json() as Promise<FolderScanResponse>;
}

export async function importFromLocalFolder(
  folderPath: string,
  relativePaths: string[],
): Promise<ImportJobResponse> {
  const res = await fetch(`${API_BASE_URL}/imports/folder/import`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ folderPath, relativePaths }),
  });
  if (!res.ok) {
    throw new Error(
      await readBackendError(res, "No pudimos importar los videos de esa carpeta."),
    );
  }
  return res.json() as Promise<ImportJobResponse>;
}

export async function fetchImportJob(jobId: string): Promise<ImportJobResponse> {
  const res = await fetch(`${API_BASE_URL}/imports/${encodeURIComponent(jobId)}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`No se pudo consultar la importación (${res.status})`);
  }
  return res.json() as Promise<ImportJobResponse>;
}

export async function fetchRecentImports(): Promise<{ items: ImportListItem[] }> {
  const res = await fetch(`${API_BASE_URL}/imports`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`No se pudo listar importaciones (${res.status})`);
  }
  return res.json() as Promise<{ items: ImportListItem[] }>;
}

export async function fetchAssets(params: {
  cursor?: string | null;
  limit?: number;
  tag?: string | null;
  orientation?: "vertical" | "horizontal" | "square" | null;
  unused?: boolean;
  minQuality?: number | null;
}): Promise<AssetsPageResponse> {
  const sp = new URLSearchParams();
  if (params.cursor) sp.set("cursor", params.cursor);
  if (params.limit) sp.set("limit", String(params.limit));
  if (params.tag && params.tag !== "Todo") sp.set("tag", params.tag);
  if (params.orientation) sp.set("orientation", params.orientation);
  if (params.unused) sp.set("unused", "true");
  if (params.minQuality != null) sp.set("min_quality", String(params.minQuality));
  const qs = sp.toString();
  const res = await fetch(`${API_BASE_URL}/assets${qs ? `?${qs}` : ""}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos cargar tu biblioteca."));
  }
  return res.json() as Promise<AssetsPageResponse>;
}

export async function fetchAsset(id: string): Promise<AssetItem> {
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`No se pudo cargar el clip (${res.status})`);
  }
  return res.json() as Promise<AssetItem>;
}

export async function fetchSimilarAssets(id: string, limit = 6): Promise<SimilarResponse> {
  const res = await fetch(
    `${API_BASE_URL}/assets/${encodeURIComponent(id)}/similar?limit=${limit}`,
    { cache: "no-store" },
  );
  if (!res.ok) {
    throw new Error(`No se pudieron cargar clips parecidos (${res.status})`);
  }
  return res.json() as Promise<SimilarResponse>;
}

export async function searchAssets(params: {
  query: string;
  chips?: string[];
  limit?: number;
}): Promise<SearchResponse> {
  const res = await fetch(`${API_BASE_URL}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    throw new Error(`Error al buscar (${res.status})`);
  }
  return res.json() as Promise<SearchResponse>;
}

export async function fetchSearchChips(query: string): Promise<ChipsResponse> {
  const res = await fetch(`${API_BASE_URL}/search/chips`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    throw new Error(`Error al extraer filtros (${res.status})`);
  }
  return res.json() as Promise<ChipsResponse>;
}

export async function patchAsset(
  id: string,
  body: {
    title?: string;
    description?: string;
    tags?: string[];
    tagItems?: Array<{ category: string; name: string }>;
    isFavorite?: boolean;
  },
): Promise<AssetItem> {
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos guardar los cambios del clip."));
  }
  return res.json() as Promise<AssetItem>;
}

export async function deleteAsset(
  assetId: string,
  permanent = false,
): Promise<{
  id: string;
  trashed: boolean;
  deleted?: boolean;
  filesRemoved?: number;
  keptSharedFiles?: boolean;
  message?: string;
}> {
  const qs = permanent ? "?permanent=true" : "";
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(assetId)}${qs}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(
      await readBackendError(
        res,
        permanent
          ? "No se pudo eliminar definitivamente el clip."
          : "No se pudo mover el clip a la papelera.",
      ),
    );
  }
  return res.json();
}

export async function trashAssets(
  assetIds: string[],
): Promise<{ trashedIds: string[]; count: number; freedBytes: number; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/assets/trash`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assetIds }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron mover los clips a la papelera."));
  }
  return res.json();
}

export async function restoreAssets(
  assetIds: string[],
): Promise<{ restoredIds: string[]; count: number; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/assets/restore`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assetIds }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron restaurar los clips."));
  }
  return res.json();
}

export async function purgeAssets(
  assetIds: string[],
): Promise<{
  deletedIds: string[];
  count: number;
  filesRemoved: number;
  keptSharedFiles: boolean;
  message?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/assets/purge`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ assetIds }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron eliminar los clips."));
  }
  return res.json();
}

export async function restoreAsset(
  assetId: string,
): Promise<{ id: string; trashed: boolean; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/restore`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo restaurar el clip."));
  }
  return res.json();
}

export async function reanalyzeAsset(
  assetId: string,
): Promise<{ assetId: string; jobId: string; status: string; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/reanalyze`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo reanalizar este clip."));
  }
  return res.json();
}

export async function patchSceneFocus(
  assetId: string,
  sceneId: number,
  focusX: number,
  focusY: number,
): Promise<{ ok: boolean; sceneId: number; focusX: number; focusY: number; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/scenes/${sceneId}/focus`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ focusX, focusY }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos guardar el punto de enfoque."));
  }
  return res.json();
}
