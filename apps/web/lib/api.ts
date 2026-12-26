export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

export async function readBackendError(res: Response, fallback: string): Promise<string> {
  const payload = (await res.json().catch(() => null)) as {
    message?: string;
    detail?: string | Array<{ msg?: string }>;
  } | null;
  if (payload?.message && typeof payload.message === "string") {
    return payload.message;
  }
  if (typeof payload?.detail === "string" && payload.detail.trim()) {
    return payload.detail;
  }
  if (Array.isArray(payload?.detail) && payload.detail[0]?.msg) {
    return payload.detail[0].msg;
  }
  return fallback;
}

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
  size: number;
  sha256?: string;
  thumbUrl: string | null;
  proxyUrl: string | null;
  originalUrl?: string | null;
  usedCount: number;
  isFavorite: boolean;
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

export function mediaUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const val = bytes / 1024 ** idx;
  return `${val >= 10 || idx === 0 ? Math.round(val) : val.toFixed(1)} ${units[idx]}`;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE_URL}/health`, {
    cache: "no-store",
  });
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
  const res = await fetch(`${API_BASE_URL}/imports`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos subir los videos. Inténtalo de nuevo."));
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
}): Promise<AssetsPageResponse> {
  const sp = new URLSearchParams();
  if (params.cursor) sp.set("cursor", params.cursor);
  if (params.limit) sp.set("limit", String(params.limit));
  if (params.tag && params.tag !== "Todo") sp.set("tag", params.tag);
  const qs = sp.toString();
  const res = await fetch(`${API_BASE_URL}/assets${qs ? `?${qs}` : ""}`, {
    cache: "no-store",
  });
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

// --- Estudio (Etapa 3) ---

export interface BrandKitItem {
  id: string;
  name: string;
  handle: string;
  iconName: string;
  primaryColor: string;
  secondaryColor: string;
  accentColor: string;
  darkColor: string;
  tone?: string;
}

export interface StylePreset {
  name: string;
  traits: string[];
  palette: string[];
}

export interface SlideContent {
  role?: string;
  headline?: string;
  body?: string;
  visual_query?: string;
  bg_color?: string;
  accent_color?: string;
  highlight_color?: string;
  text_color?: string;
  layout?: string;
  show_stickers?: boolean;
  show_tape?: boolean;
  media_asset_id?: string | null;
}

export interface SlideItem {
  id: string;
  projectId: string;
  position: number;
  role: "cover" | "content" | "cta" | string;
  label: string;
  content: SlideContent;
  renderUrl: string | null;
  mediaThumbUrl?: string | null;
  versionNum: number;
  updatedAt: string | null;
}

export interface DesignCheck {
  key: string;
  label: string;
  ok: boolean;
}

export interface ProjectSummary {
  id: string;
  jobId: string | null;
  title: string;
  idea: string;
  format: "4:5" | "1:1";
  styleName: string;
  style: { name?: string; traits?: string[]; palette?: string[] };
  caption: string;
  status: "draft" | "generating" | "ready" | "error";
  brandKit: BrandKitItem | null;
  slidesCount: number;
  checks: DesignCheck[];
  previewUrls?: string[];
  createdAt: string | null;
  updatedAt: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  slides: SlideItem[];
}

export async function fetchBrandKits(): Promise<{
  items: BrandKitItem[];
  styles: StylePreset[];
}> {
  const res = await fetch(`${API_BASE_URL}/brand-kits`, { cache: "no-store" });
  if (!res.ok) throw new Error("No se pudieron cargar las marcas.");
  return res.json();
}

export async function fetchProjects(): Promise<{ items: ProjectSummary[] }> {
  const res = await fetch(`${API_BASE_URL}/projects`, { cache: "no-store" });
  if (!res.ok) throw new Error("No se pudieron cargar los carruseles.");
  return res.json();
}

export async function createProject(body: {
  idea: string;
  brandKitId?: string;
  format?: "4:5" | "1:1";
  styleName?: string;
  sourceAssetId?: string | null;
}): Promise<{ id: string; jobId: string; status: string }> {
  const res = await fetch(`${API_BASE_URL}/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = (await res.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(err?.detail ?? "No se pudo crear el carrusel.");
  }
  return res.json();
}

export async function fetchProject(id: string): Promise<ProjectDetail> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Carrusel no encontrado.");
  return res.json();
}

export async function patchProject(
  id: string,
  body: { title?: string; caption?: string; format?: "4:5" | "1:1"; styleName?: string },
): Promise<ProjectDetail> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(id)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("No se pudo actualizar el carrusel.");
  return res.json();
}

export async function reorderSlides(
  projectId: string,
  slideIds: string[],
): Promise<ProjectDetail> {
  const res = await fetch(
    `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/reorder`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slideIds }),
    },
  );
  if (!res.ok) throw new Error("No se pudieron reordenar las diapositivas.");
  return res.json();
}

export async function editSlideByInstruction(
  slideId: string,
  instruction: string,
): Promise<{ updated: boolean; slide: SlideItem; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/slides/${encodeURIComponent(slideId)}/edit`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo aplicar el cambio."));
  }
  return res.json();
}

export async function patchSlide(
  slideId: string,
  body: {
    headline?: string;
    body?: string;
    bgColor?: string;
    accentColor?: string;
    textColor?: string;
    layout?: string;
  },
): Promise<{ updated: boolean; slide: SlideItem; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/slides/${encodeURIComponent(slideId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo guardar la diapositiva."));
  }
  return res.json();
}

export async function undoSlide(
  slideId: string,
): Promise<{ updated: boolean; slide: SlideItem; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/slides/${encodeURIComponent(slideId)}/undo`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No hay versión anterior para restaurar."));
  }
  return res.json();
}

export function exportProjectPngUrl(projectId: string, slideIds?: string[]): string {
  const sp = new URLSearchParams({ format: "png" });
  if (slideIds && slideIds.length > 0) sp.set("slide_ids", slideIds.join(","));
  return `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/export?${sp.toString()}`;
}

export function exportProjectPdfUrl(projectId: string, slideIds?: string[]): string {
  const sp = new URLSearchParams({ format: "pdf" });
  if (slideIds && slideIds.length > 0) sp.set("slide_ids", slideIds.join(","));
  return `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/export?${sp.toString()}`;
}

// --- Colecciones y Duplicados (Etapa 5) ---

export interface CollectionSummary {
  id: string;
  name: string;
  kind: "manual" | "smart";
  itemsCount: number;
  previewUrls: string[];
  updatedAt: string | null;
}

export interface CollectionDetail {
  id: string;
  name: string;
  kind: "manual" | "smart";
  itemsCount: number;
  items: AssetItem[];
}

export interface DuplicateItemInfo {
  assetId: string;
  originalName: string;
  title: string;
  duration: number;
  width: number;
  height: number;
  size: number;
  thumbUrl: string | null;
  isRecommended: boolean;
  decision: "keep" | "trash" | "pending";
}

export interface DuplicateGroupInfo {
  id: string;
  reason: "sha256" | "phash";
  label: string;
  count: number;
  totalSize: number;
  reclaimableSize: number;
  items: DuplicateItemInfo[];
}

export interface TrashedAssetInfo {
  id: string;
  title: string;
  originalName: string;
  size: number;
  duration: number;
  thumbUrl: string | null;
  trashedAt: string | null;
}

export interface DuplicatesStateResponse {
  groups: DuplicateGroupInfo[];
  openCount: number;
  totalReclaimableBytes: number;
  trashedItems: TrashedAssetInfo[];
}

export async function fetchCollections(): Promise<{
  manual: CollectionSummary[];
  smart: CollectionSummary[];
}> {
  const res = await fetch(`${API_BASE_URL}/collections`, { cache: "no-store" });
  if (!res.ok) throw new Error("No se pudieron cargar las colecciones.");
  return res.json();
}

export async function createCollection(name: string): Promise<CollectionSummary> {
  const res = await fetch(`${API_BASE_URL}/collections`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) throw new Error("No se pudo crear la colección.");
  return res.json();
}

export async function fetchCollection(id: string): Promise<CollectionDetail> {
  const res = await fetch(`${API_BASE_URL}/collections/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Colección no encontrada.");
  return res.json();
}

export async function addCollectionItems(
  collectionId: string,
  assetIds: string[],
): Promise<{ collectionId: string; added: number; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/collections/${encodeURIComponent(collectionId)}/items`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ assetIds }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron añadir los clips."));
  }
  return res.json();
}

export async function removeCollectionItem(
  collectionId: string,
  assetId: string,
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/collections/${encodeURIComponent(collectionId)}/items/${encodeURIComponent(assetId)}`,
    { method: "DELETE" },
  );
  if (!res.ok) throw new Error("No se pudo quitar el clip.");
}

export function exportCollectionZipUrl(collectionId: string): string {
  return `${API_BASE_URL}/collections/${encodeURIComponent(collectionId)}/export`;
}

export async function fetchDuplicates(): Promise<DuplicatesStateResponse> {
  const res = await fetch(`${API_BASE_URL}/duplicates`, { cache: "no-store" });
  if (!res.ok) throw new Error("No se pudieron cargar duplicados.");
  return res.json();
}

export async function resolveDuplicateGroup(
  groupId: string,
  keepAssetIds: string[],
  discardAssetIds: string[],
): Promise<{ groupId: string; freedBytes: number; trashedAssetIds: string[]; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/duplicates/${encodeURIComponent(groupId)}/resolve`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ keepAssetIds, discardAssetIds }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo resolver el grupo."));
  }
  return res.json();
}

export async function keepAllDuplicates(groupId: string): Promise<{ message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/duplicates/${encodeURIComponent(groupId)}/keep-all`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo actualizar el grupo."));
  }
  return res.json();
}

export async function undoDuplicateGroup(groupId: string): Promise<{ restored: number; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/duplicates/${encodeURIComponent(groupId)}/undo`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo deshacer."));
  }
  return res.json();
}

export async function restoreTrashedAsset(assetId: string): Promise<{ message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/duplicates/restore/${encodeURIComponent(assetId)}`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo restaurar el clip."));
  }
  return res.json();
}

// --- Ajustes editables y copia de seguridad ---

export interface BackupEntry {
  filename: string;
  size: number;
  createdAt: string;
}

export interface ProviderCatalogItem {
  id: string;
  name: string;
  kind: "local" | "cloud";
  requiresApiKey: boolean;
  envKey: string | null;
  hasKey: boolean;
  maskedKey: string | null;
  baseUrl: string;
  defaultBaseUrl: string;
  capabilities: string[];
  description: string;
  docsUrl: string;
  suggestedModels: Record<string, string[]>;
}

export interface ClassifiedModel {
  id: string;
  label: string;
  compatible: boolean;
  reason: string;
}

export interface ProviderTestResult {
  ok: boolean;
  providerId: string;
  latencyMs: number;
  message: string;
  compatibleCount?: number;
  incompatibleCount?: number;
  models: ClassifiedModel[];
}

export interface SettingsState {
  profile: "local" | "cloud" | "hybrid";
  capabilities: Record<string, { primary?: string; fallback?: string }>;
  capabilityLabels?: Record<string, string>;
  privacy: { allowCloudForVideoFrames: boolean };
  providers: ProviderCatalogItem[];
  envKeysConfigured: Record<string, boolean>;
  backups: BackupEntry[];
  message?: string;
}

export async function fetchSettings(): Promise<SettingsState> {
  const res = await fetch(`${API_BASE_URL}/settings`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron cargar los ajustes."));
  }
  return res.json();
}

export async function testProviderConnection(body: {
  providerId: string;
  capability: string;
  apiKey?: string;
  baseUrl?: string;
}): Promise<ProviderTestResult> {
  const res = await fetch(`${API_BASE_URL}/settings/providers/test`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo probar el proveedor."));
  }
  return res.json();
}

export async function deleteProviderKey(providerId: string): Promise<SettingsState> {
  const res = await fetch(
    `${API_BASE_URL}/settings/providers/${encodeURIComponent(providerId)}/key`,
    { method: "DELETE" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo eliminar la clave."));
  }
  return res.json();
}

export async function updateSettings(body: {
  profile?: "local" | "cloud" | "hybrid";
  allowCloudForVideoFrames?: boolean;
  capabilities?: Record<string, { primary?: string; fallback?: string }>;
  providerConfig?: {
    providerId: string;
    apiKey?: string;
    baseUrl?: string;
  };
}): Promise<SettingsState> {
  const res = await fetch(`${API_BASE_URL}/settings`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron guardar los ajustes."));
  }
  return res.json();
}

export async function createDatabaseBackup(): Promise<{
  ok: boolean;
  filename: string;
  size: number;
  backups: BackupEntry[];
  message?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/settings/backup`, { method: "POST" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo crear la copia de seguridad."));
  }
  return res.json();
}
