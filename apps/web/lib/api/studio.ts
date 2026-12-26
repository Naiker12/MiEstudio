import { API_BASE_URL, readBackendError } from "./client";

export interface BrandKitItem {
  id: string;
  name: string;
  handle: string;
  iconName: string;
  primaryColor: string;
  secondaryColor: string;
  accentColor: string;
  darkColor: string;
  fontHeading?: string;
  fontBody?: string;
  tone?: string;
  forbiddenPhrases?: string;
  logoUrl?: string | null;
}

export interface AttachmentItem {
  id: string;
  originalName: string;
  size: number;
  url: string;
}

export interface StylePreset {
  name: string;
  traits: string[];
  palette: string[];
}

export interface CoverVariant {
  angle: string;
  headline: string;
  body: string;
}

export interface DesignWarning {
  slideId: string | null;
  position: number | null;
  code: string;
  severity: "warn" | "error" | string;
  message: string;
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
  slide_type?: "standard" | "checklist" | "quote" | "comparison" | "before_after" | string;
  show_stickers?: boolean;
  show_tape?: boolean;
  media_asset_id?: string | null;
  media_scene_id?: number | null;
  media_quality_score?: number | null;
  focus_x?: number;
  focus_y?: number;
  source_label?: string;
  source_excerpt?: string;
}

export interface SlideItem {
  id: string;
  projectId: string;
  position: number;
  role: "cover" | "content" | "cta" | string;
  label: string;
  content: SlideContent;
  variants?: CoverVariant[];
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

export type ProjectFormat = "4:5" | "1:1" | "9:16";

export interface TemplateItem {
  id: string;
  name: string;
  description: string;
  category: string;
  format: ProjectFormat;
  styleName: string;
  definition: {
    palette?: string[];
    traits?: string[];
    slide_count?: number;
    slide_types?: string[];
    layout?: string;
    show_stickers?: boolean;
    show_tape?: boolean;
    typography_hint?: string;
  };
  thumbnailUrl: string | null;
  isBuiltin: boolean;
  createdAt: string | null;
}

export interface ImageProviderStatus {
  id: string;
  name: string;
  kind: "local" | "cloud" | string;
  ready: boolean;
  defaultModel: string;
  costHint: string;
}

export interface ImageCapabilities {
  configured: boolean;
  primaryProvider: string | null;
  primaryModel: string | null;
  primaryIsCloud: boolean;
  providers: ImageProviderStatus[];
}

export interface ProjectSummary {
  id: string;
  jobId: string | null;
  title: string;
  idea: string;
  format: ProjectFormat;
  templateId?: string | null;
  styleName: string;
  style: { name?: string; traits?: string[]; palette?: string[] };
  caption: string;
  status: "draft" | "generating" | "ready" | "error";
  publishedAt?: string | null;
  sourceId?: string | null;
  aiFallbackMessage?: string | null;
  errorMessage?: string | null;
  brandKit: BrandKitItem | null;
  slidesCount: number;
  checks: DesignCheck[];
  warnings?: DesignWarning[];
  previewUrls?: string[];
  createdAt: string | null;
  updatedAt: string | null;
}

export interface BrandRuleItem {
  id: string;
  brandKitId: string;
  ruleKey: string;
  ruleText: string;
  evidence: string | null;
  status: "suggested" | "approved" | "rejected" | string;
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

export async function fetchBrandRules(
  brandKitId: string,
): Promise<{ items: BrandRuleItem[] }> {
  const res = await fetch(
    `${API_BASE_URL}/brand-kits/${encodeURIComponent(brandKitId)}/rules`,
    { cache: "no-store" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron cargar las reglas de la marca."));
  }
  return res.json();
}

export async function analyzeBrandRules(brandKitId: string): Promise<{
  createdCount: number;
  items: BrandRuleItem[];
  message?: string;
}> {
  const res = await fetch(
    `${API_BASE_URL}/brand-kits/${encodeURIComponent(brandKitId)}/rules/analyze`,
    { method: "POST" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron analizar las correcciones."));
  }
  return res.json();
}

export async function updateBrandRuleStatus(
  brandKitId: string,
  ruleId: string,
  status: "suggested" | "approved" | "rejected",
): Promise<{ item: BrandRuleItem; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/brand-kits/${encodeURIComponent(brandKitId)}/rules/${encodeURIComponent(ruleId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo actualizar la regla."));
  }
  return res.json();
}

export async function fetchProjects(): Promise<{ items: ProjectSummary[] }> {
  const res = await fetch(`${API_BASE_URL}/projects`, { cache: "no-store" });
  if (!res.ok) throw new Error("No se pudieron cargar los carruseles.");
  return res.json();
}

export async function createBrandKit(body: {
  name: string;
  handle?: string;
  primaryColor?: string;
  secondaryColor?: string;
  accentColor?: string;
  darkColor?: string;
  fontHeading?: string;
  fontBody?: string;
  tone?: string;
  forbiddenPhrases?: string;
}): Promise<BrandKitItem & { message?: string }> {
  const res = await fetch(`${API_BASE_URL}/brand-kits`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo crear la marca."));
  }
  return res.json();
}

export async function updateBrandKit(
  brandId: string,
  body: Partial<{
    name: string;
    handle: string;
    primaryColor: string;
    secondaryColor: string;
    accentColor: string;
    darkColor: string;
    fontHeading: string;
    fontBody: string;
    tone: string;
    forbiddenPhrases: string;
  }>,
): Promise<BrandKitItem & { message?: string }> {
  const res = await fetch(`${API_BASE_URL}/brand-kits/${encodeURIComponent(brandId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo actualizar la marca."));
  }
  return res.json();
}

export async function deleteBrandKit(brandId: string): Promise<{ deleted: boolean; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/brand-kits/${encodeURIComponent(brandId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo eliminar la marca."));
  }
  return res.json();
}

export async function uploadBrandLogo(
  brandId: string,
  file: File,
): Promise<BrandKitItem & { message?: string }> {
  const form = new FormData();
  form.append("file", file, file.name);
  const res = await fetch(`${API_BASE_URL}/brand-kits/${encodeURIComponent(brandId)}/logo`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo subir el logo."));
  }
  return res.json();
}

export async function uploadAttachments(
  files: File[],
): Promise<{ items: AttachmentItem[]; message?: string }> {
  const form = new FormData();
  for (const file of files) form.append("files", file, file.name);
  const res = await fetch(`${API_BASE_URL}/attachments`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron subir las fotos."));
  }
  return res.json();
}

export async function deleteProject(
  projectId: string,
): Promise<{ id: string; trashed: boolean; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(projectId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo mover el carrusel a la papelera."));
  }
  return res.json();
}

export async function restoreProject(
  projectId: string,
): Promise<{ id: string; trashed: boolean; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/restore`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo restaurar el carrusel."));
  }
  return res.json();
}

export async function createProject(body: {
  idea: string;
  brandKitId?: string;
  format?: ProjectFormat;
  styleName?: string;
  templateId?: string | null;
  slideCount?: number;
  sourceAssetId?: string | null;
  sourceId?: string | null;
  attachmentIds?: string[];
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

export async function retryProject(
  id: string,
): Promise<{ id: string; jobId: string; status: string; message?: string }> {
  const res = await fetch(`${API_BASE_URL}/projects/${encodeURIComponent(id)}/retry`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo reintentar la generación."));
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
  body: { title?: string; caption?: string; format?: ProjectFormat; styleName?: string },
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
): Promise<{ updated: boolean; slide: SlideItem; message?: string; warning?: string | null }> {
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
    slideType?: "standard" | "checklist" | "quote" | "comparison" | "before_after";
    focusX?: number;
    focusY?: number;
    syncToScene?: boolean;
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

export async function selectCoverVariant(
  slideId: string,
  index: number,
): Promise<{ updated: boolean; slide: SlideItem; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/slides/${encodeURIComponent(slideId)}/select-variant`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ index }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo cambiar la portada."));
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

export function exportProjectMp4Url(
  projectId: string,
  secondsPerSlide = 2.5,
): string {
  const sp = new URLSearchParams({
    format: "mp4",
    seconds_per_slide: String(secondsPerSlide),
  });
  return `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/export?${sp.toString()}`;
}

export async function fetchTemplates(category?: string): Promise<{
  categories: Array<{ key: string; label: string }>;
  items: TemplateItem[];
}> {
  const sp = category && category !== "todas" ? `?category=${encodeURIComponent(category)}` : "";
  const res = await fetch(`${API_BASE_URL}/studio/templates${sp}`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudieron cargar las plantillas."));
  }
  return res.json();
}

export async function deleteTemplate(
  templateId: string,
): Promise<{ deleted: boolean; id: string; message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/studio/templates/${encodeURIComponent(templateId)}`,
    { method: "DELETE" },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo borrar la plantilla."));
  }
  return res.json();
}

export async function extractStyleFromImage(params: {
  file: File;
  name?: string;
  projectId?: string;
}): Promise<{
  item: TemplateItem;
  style: TemplateItem["definition"];
  warning?: string | null;
  message?: string;
}> {
  const form = new FormData();
  form.append("file", params.file, params.file.name);
  if (params.name?.trim()) form.append("name", params.name.trim());
  if (params.projectId) form.append("projectId", params.projectId);
  const res = await fetch(`${API_BASE_URL}/studio/styles/from-image`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo extraer el estilo de la imagen."));
  }
  return res.json();
}

export async function fetchImageCapabilities(): Promise<ImageCapabilities> {
  const res = await fetch(`${API_BASE_URL}/studio/image-capabilities`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo consultar el motor de imágenes."));
  }
  return res.json();
}

export async function generateSlideImage(
  slideId: string,
  body: { prompt: string; providerId?: string | null },
): Promise<{
  updated: boolean;
  provider?: string | null;
  imageUrl?: string;
  slide: SlideItem;
  message?: string;
}> {
  const res = await fetch(
    `${API_BASE_URL}/slides/${encodeURIComponent(slideId)}/generate-image`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo generar la imagen."));
  }
  return res.json();
}

export async function markProjectPublished(
  projectId: string,
  published: boolean,
): Promise<ProjectDetail & { message?: string }> {
  const res = await fetch(
    `${API_BASE_URL}/projects/${encodeURIComponent(projectId)}/mark-published`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ published }),
    },
  );
  if (!res.ok) {
    throw new Error(await readBackendError(res, "No se pudo actualizar el estado de publicación."));
  }
  return res.json();
}
