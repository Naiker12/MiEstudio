import { API_BASE_URL, readBackendError } from "./client";

export interface SourceItem {
  id: string;
  kind: "text" | "url" | "pdf" | "voice" | string;
  title: string;
  origin: string;
  charCount: number;
  preview: string;
  meta: Record<string, unknown>;
  createdAt: string | null;
  text?: string;
  engine?: string;
}

export async function createTextSource(body: {
  title?: string;
  text: string;
}): Promise<SourceItem> {
  const res = await fetch(`${API_BASE_URL}/sources/text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos leer el texto."));
  }
  return res.json();
}

export async function createUrlSource(url: string): Promise<SourceItem> {
  const res = await fetch(`${API_BASE_URL}/sources/url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos leer ese enlace."));
  }
  return res.json();
}

export async function createPdfSource(file: File): Promise<SourceItem> {
  const form = new FormData();
  form.append("file", file, file.name);
  const res = await fetch(`${API_BASE_URL}/sources/pdf`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos leer el PDF."));
  }
  return res.json();
}

export async function transcribeVoiceSource(
  blob: Blob,
  filename = "nota_voz.webm",
): Promise<SourceItem> {
  const form = new FormData();
  form.append("file", blob, filename);
  const res = await fetch(`${API_BASE_URL}/sources/transcribe`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No pudimos transcribir el audio."));
  }
  return res.json();
}
