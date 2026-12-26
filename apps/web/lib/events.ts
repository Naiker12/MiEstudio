import { API_BASE_URL } from "./api";

export interface JobEvent {
  seq: number;
  type: string;
  assetId?: string;
  step?: string;
  label?: string;
  value?: number;
  text?: string;
  tag?: string;
  thumbUrl?: string;
  proxyUrl?: string;
  duration?: number;
  width?: number;
  height?: number;
  scenesCount?: number;
  done?: number;
  failed?: number;
  total?: number;
  error?: string;
  status?: string;
  originalName?: string;
  size?: number;
  [key: string]: unknown;
}

/**
 * Suscripción SSE con soporte de reconexión vía last_event_id.
 */
export function subscribeJobEvents(
  jobId: string,
  lastEventId: number,
  onEvent: (event: JobEvent) => void,
  onError?: (err: Event) => void,
): EventSource {
  const sp = new URLSearchParams({ job: jobId });
  if (lastEventId > 0) sp.set("last_event_id", String(lastEventId));
  const source = new EventSource(`${API_BASE_URL}/events?${sp.toString()}`);

  source.onmessage = (message) => {
    try {
      const parsed = JSON.parse(message.data) as JobEvent;
      onEvent(parsed);
    } catch {
      // Ignora mensajes no JSON
    }
  };
  if (onError) {
    source.onerror = onError;
  }
  return source;
}
