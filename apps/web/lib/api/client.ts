const EXPLICIT_API_URL = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");

// En el navegador siempre usamos el proxy same-origin (/backend) definido en next.config.ts.
// Así evitamos CORS tanto en localhost y 127.0.0.1 como en IPs LAN (ej. 192.168.1.212:3000),
// manteniendo FastAPI protegido exclusivamente en 127.0.0.1.
export const API_BASE_URL =
  EXPLICIT_API_URL && EXPLICIT_API_URL.startsWith("/")
    ? EXPLICIT_API_URL
    : typeof window !== "undefined"
      ? "/backend"
      : (EXPLICIT_API_URL ?? "http://127.0.0.1:8000");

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
