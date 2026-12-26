import { API_BASE_URL, readBackendError } from "./client";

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

export interface WatcherStatus {
  enabled: boolean;
  running: boolean;
  watchDir: string;
  importedCount: number;
  lastScanAt: number | null;
  lastError: string | null;
}

export interface RequirementCheck {
  key: string;
  label: string;
  ok: boolean;
  detail: string;
  fix: string;
}

export interface SystemRequirementsResponse {
  os: string;
  python: string;
  ramGb: number | null;
  diskFreeGb: number | null;
  recommendedModel: string;
  checks: RequirementCheck[];
}

export interface SettingsState {
  profile: "local" | "cloud" | "hybrid";
  capabilities: Record<string, { primary?: string; fallback?: string }>;
  capabilityLabels?: Record<string, string>;
  privacy: { allowCloudForVideoFrames: boolean };
  watchDir?: string;
  watcher?: WatcherStatus;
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
  watchDir?: string;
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

export async function fetchSystemRequirements(): Promise<SystemRequirementsResponse> {
  const res = await fetch(`${API_BASE_URL}/settings/requirements`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron revisar los requisitos del equipo."));
  }
  return res.json();
}

export async function triggerWatchScan(): Promise<{
  ok: boolean;
  enabled: boolean;
  imported: number;
  skipped: number;
  pending: number;
  error?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/settings/watch/scan`, { method: "POST" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo escanear la carpeta vigilada."));
  }
  return res.json();
}

export interface SystemCapabilitiesResponse {
  semanticSearch: {
    installed: boolean;
    enabled: boolean;
    active: boolean;
    label: string;
    hint: string;
    vectorsCount: number;
    assetsCount: number;
  };
  transcription: {
    localInstalled: boolean;
    allowCloudForAudio: boolean;
    active: boolean;
    candidates: string[];
    label: string;
  };
  vision: {
    allowCloudForVideoFrames: boolean;
    active: boolean;
    candidates: string[];
  };
  text: {
    active: boolean;
    candidates: string[];
  };
  ffmpeg: { available: boolean };
}

export async function fetchSystemCapabilities(): Promise<SystemCapabilitiesResponse> {
  const res = await fetch(`${API_BASE_URL}/system/capabilities`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(
      await readBackendError(res, "No se pudo consultar el estado de la inteligencia artificial."),
    );
  }
  return res.json();
}

export async function reindexLibrary(): Promise<{
  ok: boolean;
  assetsIndexed: number;
  vectorsCount: number;
  semanticActive: boolean;
  message?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/library/reindex`, { method: "POST" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo reindexar la biblioteca."));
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
