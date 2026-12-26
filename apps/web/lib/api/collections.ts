import { API_BASE_URL, readBackendError } from "./client";
import type { AssetItem } from "./library";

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

export async function undoDuplicateGroup(
  groupId: string,
): Promise<{ restored: number; message?: string }> {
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

export async function renameCollection(
  collectionId: string,
  name: string,
): Promise<{ id: string; name: string; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/collections/${encodeURIComponent(collectionId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo renombrar la colección."));
  }
  return res.json();
}

export async function deleteCollection(
  collectionId: string,
): Promise<{ deleted: boolean; id: string; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/collections/${encodeURIComponent(collectionId)}`,
    { method: "DELETE" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo eliminar la colección."));
  }
  return res.json();
}

export interface TrashStateResponse {
  assets: TrashedAssetInfo[];
  projects: Array<{
    id: string;
    title: string;
    slidesCount: number;
    trashedAt: string | null;
  }>;
  totalAssets: number;
  totalProjects: number;
  totalReclaimableBytes: number;
}

export async function fetchTrash(): Promise<TrashStateResponse> {
  const res = await fetch(`${API_BASE_URL}/trash`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo cargar la papelera."));
  }
  return res.json();
}

export async function emptyTrash(): Promise<{
  ok: boolean;
  deletedAssets: number;
  deletedProjects: number;
  filesRemoved: number;
  message?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/trash`, { method: "DELETE" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo vaciar la papelera."));
  }
  return res.json();
}
