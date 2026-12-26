import type { ComponentType } from "react";
import { AudioLines, Eye, ImageIcon, MessageSquareText, Search } from "lucide-react";

export const CAPABILITIES: Array<{
  key: string;
  label: string;
  hint: string;
  icon: ComponentType<{ className?: string }>;
}> = [
  { key: "text", label: "Texto & Guiones", hint: "Guiones, etiquetas y cambios por texto", icon: MessageSquareText },
  { key: "vision", label: "Visión & Reconocimiento", hint: "Describir fotogramas de video", icon: Eye },
  { key: "embed", label: "Búsqueda semántica", hint: "Vectores para buscar por idea", icon: Search },
  { key: "transcribe", label: "Transcripción de audio", hint: "Convertir voz a texto en español", icon: AudioLines },
  { key: "image", label: "Generación de imágenes", hint: "Fondos y visuales cuando falte clip", icon: ImageIcon },
];

export const PROFILE_LABELS: Record<"local" | "cloud" | "hybrid", string> = {
  local: "Local",
  cloud: "Nube",
  hybrid: "Mixto",
};

const PROVIDER_ALIASES: Record<string, string> = {
  google: "gemini",
  claude: "anthropic",
};

export function parseProviderAndModel(spec: string | undefined): {
  providerId: string;
  modelId: string;
} {
  if (!spec || !spec.includes("/")) {
    return { providerId: "ollama", modelId: spec ?? "" };
  }
  const idx = spec.indexOf("/");
  const raw = spec.slice(0, idx).toLowerCase();
  return { providerId: PROVIDER_ALIASES[raw] ?? raw, modelId: spec.slice(idx + 1) };
}
