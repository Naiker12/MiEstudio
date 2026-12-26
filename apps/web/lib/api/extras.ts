import { API_BASE_URL, readBackendError } from "./client";

export interface IntegrationsStatus {
  canva: {
    configured: boolean;
    connected: boolean;
    redirectUri: string;
    scopes: string[];
    rateLimitHint: string;
  };
  gdrive: {
    configured: boolean;
    pickerConfigured: boolean;
    connected: boolean;
    redirectUri: string;
    scopes: string[];
    note: string;
  };
  dropbox: {
    configured: boolean;
    available: boolean;
    note: string;
  };
  mobileLan: {
    enabled: boolean;
    note: string;
  };
}

export interface BrollMatchItem {
  index: number;
  line: string;
  score: number;
  match: {
    assetId: string;
    title: string;
    sceneId: number | null;
    startS: number;
    endS: number;
    thumbUrl: string | null;
  } | null;
}

export interface CalendarEntry {
  id: string;
  title: string;
  format: string;
  status: "published" | "scheduled" | "draft";
  brandName: string;
  scheduledAt: string | null;
  publishedAt: string | null;
  dateKey: string | null;
}

export async function fetchIntegrationsStatus(): Promise<IntegrationsStatus> {
  const res = await fetch(`${API_BASE_URL}/integrations/status`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo consultar el estado de conexiones."));
  }
  return res.json();
}

export async function startIntegrationAuth(
  provider: "canva" | "gdrive",
): Promise<{ authorizeUrl: string; state: string }> {
  const res = await fetch(`${API_BASE_URL}/integrations/${provider}/auth/start`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo iniciar la autorización."));
  }
  return res.json();
}

export async function disconnectIntegration(
  provider: "canva" | "gdrive",
): Promise<{ disconnected: boolean; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/integrations/${provider}/disconnect`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo desconectar."));
  }
  return res.json();
}

export async function sendPptxToCanva(
  blob: Blob,
  filename: string,
  title: string,
): Promise<{ jobId: string; status: string; editUrl?: string | null; message?: string }> {
  const form = new FormData();
  form.append("file", blob, filename);
  form.append("title", title);
  const res = await fetch(`${API_BASE_URL}/integrations/canva/import`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo enviar el carrusel a Canva."));
  }
  return res.json();
}

export function assetSubtitlesUrl(assetId: string, fmt: "srt" | "vtt"): string {
  return `${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/subtitles?format=${fmt}`;
}

export async function createShortClip(
  assetId: string,
  body: { startS: number; endS: number; title?: string },
): Promise<{
  clipUrl: string;
  title: string;
  startS: number;
  endS: number;
  durationS: number;
  message?: string;
}> {
  const res = await fetch(`${API_BASE_URL}/assets/${encodeURIComponent(assetId)}/clip`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo recortar el clip."));
  }
  return res.json();
}

export async function matchBrollScript(
  script: string,
): Promise<{ items: BrollMatchItem[]; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/studio/broll/match`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ script }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron sugerir clips para el guion."));
  }
  return res.json();
}

export async function renderBrollVideo(
  segments: Array<{ assetId: string; startS: number; endS: number }>,
): Promise<{ videoUrl: string; segmentsCount: number; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/studio/broll/render`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ segments }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo armar el video B-roll."));
  }
  return res.json();
}

export async function fetchStudioCalendar(month?: string): Promise<{
  month: string;
  scheduled: CalendarEntry[];
  unscheduled: CalendarEntry[];
}> {
  const sp = month ? `?month=${encodeURIComponent(month)}` : "";
  const res = await fetch(`${API_BASE_URL}/studio/calendar${sp}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo cargar el calendario."));
  }
  return res.json();
}

export async function scheduleProject(
  projectId: string,
  scheduledAt: string | null,
): Promise<{ id: string; scheduledAt: string | null; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/schedule`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scheduledAt }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo guardar la fecha programada."));
  }
  return res.json();
}
