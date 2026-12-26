"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowRight,
  Brain,
  Check,
  Cloud,
  FileText,
  Film,
  ImagePlus,
  LayoutTemplate,
  Link2,
  Loader2,
  Mic,
  Plus,
  Sparkles,
  Square,
  Sun,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import {
  analyzeBrandRules,
  createPdfSource,
  createProject,
  createTextSource,
  createUrlSource,
  deleteProject,
  fetchAssets,
  fetchBrandKits,
  fetchBrandRules,
  fetchProjects,
  mediaUrl,
  transcribeVoiceSource,
  updateBrandRuleStatus,
  uploadAttachments,
  type AssetItem,
  type AttachmentItem,
  type ProjectFormat,
  type SourceItem,
  type TemplateItem,
} from "@/lib/api";
import { spring } from "@/components/motion/presets";
import { TemplateGalleryModal } from "./components/template-gallery-modal";
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox";

const CARD_BG_CLASSES = ["bg-pink", "bg-lime", "bg-lavender/75", "bg-pink-strong/80"];
const SLIDE_COUNT_OPTIONS = [3, 4, 5, 6, 7, 8, 9, 10].map((n) => ({
  value: n,
  label: `${n} slides`,
}));

export function StudioHome() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [idea, setIdea] = useState("");
  const [brandKitId, setBrandKitId] = useState("cafe-sol");
  const [styleName, setStyleName] = useState("Collage de recortes");
  const [format, setFormat] = useState<ProjectFormat>("4:5");
  const [selectedTemplate, setSelectedTemplate] = useState<TemplateItem | null>(null);
  const [galleryOpen, setGalleryOpen] = useState(false);
  const [slideCount, setSlideCount] = useState(6);
  const [attachedClip, setAttachedClip] = useState<AssetItem | null>(null);
  const [attachedPhotos, setAttachedPhotos] = useState<AttachmentItem[]>([]);
  const [uploadingPhotos, setUploadingPhotos] = useState(false);
  const [attachedSource, setAttachedSource] = useState<SourceItem | null>(null);
  const [sourceTab, setSourceTab] = useState<null | "text" | "url" | "pdf" | "voice">(null);
  const [sourceTextDraft, setSourceTextDraft] = useState("");
  const [sourceUrlDraft, setSourceUrlDraft] = useState("");
  const [sourceBusy, setSourceBusy] = useState(false);
  const [recording, setRecording] = useState(false);
  const [pickerOpen, setPickerOpen] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const { data: brandData } = useQuery({
    queryKey: ["brand-kits"],
    queryFn: fetchBrandKits,
  });

  const { data: brandRulesData } = useQuery({
    queryKey: ["brand-rules", brandKitId],
    queryFn: () => fetchBrandRules(brandKitId),
  });

  const { data: projectsData } = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
  });

  const { data: libraryData } = useQuery({
    queryKey: ["assets-picker"],
    queryFn: () => fetchAssets({ limit: 12 }),
    enabled: pickerOpen,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      createProject({
        idea:
          idea.trim() ||
          attachedSource?.title ||
          "cómo manejo mi negocio con IA",
        brandKitId,
        format,
        styleName,
        templateId: selectedTemplate?.id ?? null,
        slideCount,
        sourceAssetId: attachedClip?.id ?? null,
        sourceId: attachedSource?.id ?? null,
        attachmentIds: attachedPhotos.map((p) => p.id),
      }),
    onSuccess: (res) => {
      router.push(`/studio/${res.id}`);
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "Error al crear carrusel.");
    },
  });

  const analyzeRulesMutation = useMutation({
    mutationFn: () => analyzeBrandRules(brandKitId),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["brand-rules", brandKitId] });
      toast.info(res.message ?? "Análisis completado.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo analizar la marca.");
    },
  });

  const ruleStatusMutation = useMutation({
    mutationFn: ({
      ruleId,
      status,
    }: {
      ruleId: string;
      status: "approved" | "rejected";
    }) => updateBrandRuleStatus(brandKitId, ruleId, status),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["brand-rules", brandKitId] });
      toast.success(res.message ?? "Regla actualizada.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo actualizar la regla.");
    },
  });

  const handlePhotoUpload = async (fileList: FileList | null) => {
    const files = Array.from(fileList ?? []);
    if (files.length === 0) return;
    setUploadingPhotos(true);
    try {
      const res = await uploadAttachments(files);
      setAttachedPhotos((prev) => [...prev, ...res.items]);
      toast.success(res.message ?? "Fotos adjuntadas.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudieron subir las fotos.");
    } finally {
      setUploadingPhotos(false);
    }
  };

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId: string) => deleteProject(projectId),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      void queryClient.invalidateQueries({ queryKey: ["trash"] });
      void queryClient.invalidateQueries({ queryKey: ["assets"] });
      toast.success(res.message ?? "Carrusel movido a la papelera.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo mover a la papelera.");
    },
  });

  const handleLoadTextSource = async () => {
    if (!sourceTextDraft.trim()) return;
    setSourceBusy(true);
    try {
      const src = await createTextSource({ text: sourceTextDraft });
      setAttachedSource(src);
      if (!idea.trim()) setIdea(src.title);
      setSourceTextDraft("");
      setSourceTab(null);
      toast.success("Texto listo como fuente del carrusel.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo leer el texto.");
    } finally {
      setSourceBusy(false);
    }
  };

  const handleLoadUrlSource = async () => {
    if (!sourceUrlDraft.trim()) return;
    setSourceBusy(true);
    try {
      const src = await createUrlSource(sourceUrlDraft.trim());
      setAttachedSource(src);
      if (!idea.trim()) setIdea(src.title);
      setSourceUrlDraft("");
      setSourceTab(null);
      toast.success("Enlace leído de forma segura.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo leer el enlace.");
    } finally {
      setSourceBusy(false);
    }
  };

  const handlePdfUpload = async (file: File | null) => {
    if (!file) return;
    setSourceBusy(true);
    try {
      const src = await createPdfSource(file);
      setAttachedSource(src);
      if (!idea.trim()) setIdea(src.title);
      setSourceTab(null);
      toast.success(`PDF procesado: ${src.title}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo leer el PDF.");
    } finally {
      setSourceBusy(false);
    }
  };

  const handleAudioBlob = async (blob: Blob, filename: string) => {
    setSourceBusy(true);
    try {
      const src = await transcribeVoiceSource(blob, filename);
      setAttachedSource(src);
      if (!idea.trim()) setIdea(src.title);
      setSourceTab(null);
      toast.success("Nota de voz transcrita.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo transcribir el audio.");
    } finally {
      setSourceBusy(false);
    }
  };

  const toggleRecording = async () => {
    if (recording) {
      mediaRecorderRef.current?.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunksRef.current = [];
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: mr.mimeType || "audio/webm" });
        void handleAudioBlob(blob, "nota_voz.webm");
      };
      mediaRecorderRef.current = mr;
      mr.start();
      setRecording(true);
    } catch {
      toast.error("No pudimos acceder al micrófono. También puedes subir un archivo de audio.");
    }
  };

  const brands = brandData?.items ?? [];
  const projects = projectsData?.items ?? [];
  const brandRules = brandRulesData?.items ?? [];

  return (
    <div className="space-y-8">
      {/* Bloque lima hero fiel a la maqueta */}
      <section className="rounded-panel bg-lime px-6 py-12 text-center sm:px-10 sm:py-14">
        <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-[2.65rem]">
          ¿Qué vamos a{" "}
          <span className="underline decoration-pink-strong decoration-[5px] underline-offset-[10px]">
            crear
          </span>{" "}
          hoy?
        </h1>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMutation.mutate();
          }}
          className="mx-auto mt-8 flex max-w-3xl flex-wrap items-center gap-2 rounded-[2rem] border border-ink/10 bg-cream px-4 py-2.5 shadow-sm sm:flex-nowrap"
        >
          <input
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            placeholder="cómo manejo mi negocio con IA"
            className="min-w-[180px] flex-1 bg-transparent px-2 text-base text-ink placeholder:text-muted focus:outline-none"
          />

          {/* E1: Adjunto saltando dentro de la caja con resorte */}
          <AnimatePresence>
            {attachedClip && (
              <motion.span
                initial={{ opacity: 0, scale: 0.5 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.5 }}
                transition={spring}
                className="inline-flex max-w-[140px] items-center gap-1 rounded-full bg-pink px-2.5 py-1 text-xs font-medium text-ink"
              >
                <span className="truncate">{attachedClip.title}</span>
                <button
                  type="button"
                  onClick={() => setAttachedClip(null)}
                  aria-label="Quitar clip"
                >
                  <X className="size-3" />
                </button>
              </motion.span>
            )}
            {attachedSource && (
              <motion.span
                initial={{ opacity: 0, scale: 0.5 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.5 }}
                transition={spring}
                className="inline-flex max-w-[155px] items-center gap-1 rounded-full bg-lavender/65 px-2.5 py-1 text-xs font-medium text-ink"
              >
                <FileText className="size-3 shrink-0" />
                <span className="truncate">{attachedSource.title}</span>
                <button
                  type="button"
                  onClick={() => setAttachedSource(null)}
                  aria-label="Quitar fuente"
                >
                  <X className="size-3" />
                </button>
              </motion.span>
            )}
            {attachedPhotos.length > 0 && (
              <motion.span
                initial={{ opacity: 0, scale: 0.5 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.5 }}
                transition={spring}
                className="inline-flex items-center gap-1 rounded-full bg-lime px-2.5 py-1 text-xs font-medium text-ink"
              >
                <ImagePlus className="size-3 shrink-0" />
                <span>
                  {attachedPhotos.length}{" "}
                  {attachedPhotos.length === 1 ? "foto" : "fotos"}
                </span>
                <button
                  type="button"
                  onClick={() => setAttachedPhotos([])}
                  aria-label="Quitar fotos"
                >
                  <X className="size-3" />
                </button>
              </motion.span>
            )}
          </AnimatePresence>

          <label
            title="Subir varias fotos para repartir en el carrusel"
            className="grid size-9 shrink-0 cursor-pointer place-items-center rounded-full border border-border bg-cream text-ink transition-colors hover:bg-surface"
          >
            {uploadingPhotos ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <ImagePlus className="size-4" />
            )}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif"
              multiple
              className="hidden"
              onChange={(e) => {
                void handlePhotoUpload(e.target.files);
                e.target.value = "";
              }}
            />
          </label>

          <button
            type="button"
            onClick={() => setPickerOpen(true)}
            title="Adjuntar un clip de tu biblioteca"
            className="grid size-9 shrink-0 place-items-center rounded-full border border-border bg-cream text-ink transition-colors hover:bg-surface"
          >
            <Plus className="size-4" />
          </button>

          <div className="w-36 shrink-0">
            <Combobox
              items={
                brands.length > 0
                  ? brands
                  : [
                      { id: "cafe-sol", name: "Café Sol", handle: "@cafesol", iconName: "sun", primaryColor: "#dfe600", secondaryColor: "#f2c1ea", accentColor: "#ad99d5", darkColor: "#2b2723" },
                      { id: "taller-nube", name: "Taller Nube", handle: "@tallernube", iconName: "cloud", primaryColor: "#dfe600", secondaryColor: "#e793cc", accentColor: "#9db4ee", darkColor: "#2b2723" },
                    ]
              }
              value={
                (brands.length > 0
                  ? brands
                  : [
                      { id: "cafe-sol", name: "Café Sol", handle: "@cafesol", iconName: "sun", primaryColor: "#dfe600", secondaryColor: "#f2c1ea", accentColor: "#ad99d5", darkColor: "#2b2723" },
                      { id: "taller-nube", name: "Taller Nube", handle: "@tallernube", iconName: "cloud", primaryColor: "#dfe600", secondaryColor: "#e793cc", accentColor: "#9db4ee", darkColor: "#2b2723" },
                    ]
                ).find((b) => b.id === brandKitId) ?? null
              }
              onValueChange={(next) => {
                if (next) setBrandKitId(next.id);
              }}
              itemToStringLabel={(b) => b.name}
              itemToStringValue={(b) => b.name}
              isItemEqualToValue={(a, b) => a.id === b.id}
            >
              <ComboboxInput
                aria-label="Marca"
                placeholder="Marca"
                wrapperClassName="rounded-full bg-card"
                className="h-9 py-1 pl-3 pr-8 text-xs"
              />
              <ComboboxContent>
                <ComboboxEmpty>Sin marcas.</ComboboxEmpty>
                <ComboboxList>
                  {(b) => (
                    <ComboboxItem key={b.id} value={b}>
                      <span className="inline-flex items-center gap-2 text-xs font-medium">
                        {b.id === "taller-nube" ? (
                          <Cloud className="size-3.5 text-indigo-500" />
                        ) : (
                          <Sun className="size-3.5 text-amber-500" />
                        )}
                        {b.name}
                      </span>
                    </ComboboxItem>
                  )}
                </ComboboxList>
              </ComboboxContent>
            </Combobox>
          </div>

          <div className="w-[108px] shrink-0">
            <Combobox
              items={SLIDE_COUNT_OPTIONS}
              value={
                SLIDE_COUNT_OPTIONS.find((opt) => opt.value === slideCount) ??
                SLIDE_COUNT_OPTIONS[3]
              }
              onValueChange={(next) => {
                if (next) setSlideCount(next.value);
              }}
              itemToStringLabel={(opt) => opt.label}
              itemToStringValue={(opt) => opt.label}
              isItemEqualToValue={(a, b) => a.value === b.value}
              autoHighlight
            >
              <ComboboxInput
                aria-label="Número de diapositivas"
                placeholder="Slides"
                wrapperClassName="rounded-full bg-card"
                className="h-9 py-1 pl-3 pr-8 text-xs"
              />
              <ComboboxContent className="min-w-[140px]">
                <ComboboxEmpty>Sin opciones.</ComboboxEmpty>
                <ComboboxList>
                  {(opt) => (
                    <ComboboxItem key={opt.value} value={opt}>
                      <span className="text-xs font-medium">{opt.label}</span>
                    </ComboboxItem>
                  )}
                </ComboboxList>
              </ComboboxContent>
            </Combobox>
          </div>

          <button
            type="submit"
            disabled={createMutation.isPending}
            className="inline-flex shrink-0 items-center gap-2 rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.02] disabled:opacity-60"
          >
            {createMutation.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : null}
            Generar
          </button>
        </form>

        {/* Entradas rápidas: Texto, Enlace, PDF, Nota de voz y Formato */}
        <div className="mx-auto mt-4 flex max-w-2xl flex-wrap justify-center gap-2">
          {(["4:5", "1:1", "9:16"] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => setFormat(fmt)}
              className={`rounded-full px-3 py-1.5 font-mono text-[11px] font-semibold transition-colors ${
                format === fmt
                  ? "bg-ink text-cream"
                  : "border border-ink/15 bg-cream/70 text-ink hover:bg-cream"
              }`}
            >
              {fmt}
            </button>
          ))}
          {(
            [
              { key: "text", label: "Pegar texto", icon: FileText },
              { key: "url", label: "Desde enlace", icon: Link2 },
              { key: "pdf", label: "Subir PDF", icon: Upload },
              { key: "voice", label: "Nota de voz", icon: Mic },
            ] as const
          ).map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              type="button"
              onClick={() => setSourceTab((cur) => (cur === key ? null : key))}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold transition-colors ${
                sourceTab === key
                  ? "bg-ink text-cream"
                  : "bg-cream/85 text-ink hover:bg-cream"
              }`}
            >
              <Icon className="size-3.5" />
              {label}
            </button>
          ))}
        </div>

        <AnimatePresence>
          {sourceTab && (
            <motion.div
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              className="mx-auto mt-3 max-w-2xl rounded-2xl border border-ink/10 bg-cream p-4 text-left shadow-sm"
            >
              {sourceTab === "text" && (
                <div className="space-y-2.5">
                  <textarea
                    value={sourceTextDraft}
                    onChange={(e) => setSourceTextDraft(e.target.value)}
                    rows={4}
                    placeholder="Pega aquí tu artículo, guion o notas para repartirlas en diapositivas…"
                    className="w-full rounded-xl border border-border bg-card p-3 text-sm text-ink focus:border-ink focus:outline-none"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setSourceTab(null)}
                      className="rounded-full border border-border px-3 py-1.5 text-xs font-medium text-ink"
                    >
                      Cancelar
                    </button>
                    <button
                      type="button"
                      disabled={sourceBusy || sourceTextDraft.trim().length < 15}
                      onClick={() => void handleLoadTextSource()}
                      className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-1.5 text-xs font-semibold text-cream disabled:opacity-50"
                    >
                      {sourceBusy ? <Loader2 className="size-3.5 animate-spin" /> : null}
                      Usar texto
                    </button>
                  </div>
                </div>
              )}

              {sourceTab === "url" && (
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    value={sourceUrlDraft}
                    onChange={(e) => setSourceUrlDraft(e.target.value)}
                    placeholder="https://ejemplo.com/mi-articulo"
                    className="flex-1 rounded-xl border border-border bg-card px-3 py-2 text-sm text-ink focus:border-ink focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={sourceBusy || !sourceUrlDraft.trim()}
                    onClick={() => void handleLoadUrlSource()}
                    className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-cream disabled:opacity-50"
                  >
                    {sourceBusy ? <Loader2 className="size-3.5 animate-spin" /> : null}
                    Leer enlace
                  </button>
                </div>
              )}

              {sourceTab === "pdf" && (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-muted">
                    Selecciona un PDF de hasta 15 MB (con texto seleccionable).
                  </p>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-cream hover:opacity-90">
                    {sourceBusy ? <Loader2 className="size-3.5 animate-spin" /> : <Upload className="size-3.5" />}
                    Elegir PDF
                    <input
                      type="file"
                      accept=".pdf,application/pdf"
                      className="hidden"
                      disabled={sourceBusy}
                      onChange={(e) => {
                        void handlePdfUpload(e.target.files?.[0] ?? null);
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>
              )}

              {sourceTab === "voice" && (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={sourceBusy}
                      onClick={() => void toggleRecording()}
                      className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition-colors ${
                        recording
                          ? "bg-pink-strong text-ink"
                          : "bg-ink text-cream"
                      }`}
                    >
                      {recording ? <Square className="size-3.5 fill-current" /> : <Mic className="size-3.5" />}
                      {recording ? "Detener y transcribir" : "Grabar idea"}
                    </button>
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-border bg-card px-3.5 py-2 text-xs font-medium text-ink hover:bg-surface">
                      <Upload className="size-3.5" />
                      Subir audio
                      <input
                        type="file"
                        accept=".webm,.wav,.mp3,.m4a,.ogg,.opus,audio/*"
                        className="hidden"
                        disabled={sourceBusy}
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (file) void handleAudioBlob(file, file.name);
                          e.target.value = "";
                        }}
                      />
                    </label>
                  </div>
                  <p className="text-[11px] text-muted">
                    {sourceBusy
                      ? "Transcribiendo audio…"
                      : "Usa el motor configurado en Ajustes → Transcripción."}
                  </p>
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </section>

      {/* 3 tarjetas de modo */}
      <div className="grid gap-4 md:grid-cols-3">
        <button
          type="button"
          onClick={() => {
            setStyleName("Collage de recortes");
            setSelectedTemplate(null);
            setAttachedClip(null);
            toast.info("Modo: Desde cero (Collage de recortes).");
          }}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            styleName === "Collage de recortes" && !attachedClip
              ? "border-ink bg-pink/75"
              : "border-pink-strong/40 bg-pink/55"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-cream/85 text-ink">
            <Sparkles className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Desde cero</h2>
            <p className="text-xs text-ink/75">Empieza un lienzo en blanco</p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setPickerOpen(true)}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            attachedClip
              ? "border-ink bg-lavender/55"
              : "border-lavender/50 bg-lavender/35"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-cream/85 text-ink">
            <Film className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Reutilizar contenido</h2>
            <p className="text-xs text-ink/75">Convierte un video en carrusel</p>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setGalleryOpen(true)}
          className={`flex items-center gap-4 rounded-card border p-5 text-left transition-transform hover:-translate-y-0.5 ${
            selectedTemplate || styleName !== "Collage de recortes"
              ? "border-ink bg-card"
              : "border-border bg-card"
          }`}
        >
          <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-surface text-ink">
            <LayoutTemplate className="size-5" />
          </span>
          <div>
            <h2 className="text-base font-semibold text-ink">Usar plantilla</h2>
            <p className="text-xs text-ink/75">
              {selectedTemplate ? `${selectedTemplate.name} · ${selectedTemplate.format}` : "Abre la galería o copia un estilo"}
            </p>
          </div>
        </button>
      </div>

      {/* La marca aprende de tus correcciones */}
      <section className="space-y-3 rounded-panel border border-border bg-card p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <span className="grid size-9 place-items-center rounded-xl bg-lime-soft text-ink">
              <Brain className="size-4" />
            </span>
            <div>
              <h2 className="text-base font-bold text-ink">Marca que aprende</h2>
              <p className="text-xs text-muted">
                Detecta patrones de tus ediciones en «
                {brands.find((b) => b.id === brandKitId)?.name ?? brandKitId}» y solo aplica las reglas que apruebes.
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={analyzeRulesMutation.isPending}
            onClick={() => analyzeRulesMutation.mutate()}
            className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
          >
            {analyzeRulesMutation.isPending ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <Sparkles className="size-3.5" />
            )}
            Analizar correcciones
          </button>
        </div>

        {brandRules.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border bg-cream px-4 py-3 text-xs text-muted">
            Edita algunas diapositivas de esta marca y pulsa <strong className="text-ink">Analizar correcciones</strong> para ver sugerencias.
          </p>
        ) : (
          <ul className="grid gap-2.5 md:grid-cols-2">
            {brandRules.map((rule) => (
              <li
                key={rule.id}
                className="flex items-start justify-between gap-3 rounded-2xl border border-border bg-cream p-3.5"
              >
                <div className="min-w-0 space-y-0.5">
                  <p className="text-xs font-semibold text-ink">{rule.ruleText}</p>
                  {rule.evidence && (
                    <p className="text-[11px] text-muted">{rule.evidence}</p>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  {rule.status === "approved" ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-lime px-2.5 py-1 text-[10px] font-semibold text-ink">
                      <Check className="size-3" /> Aprobada
                    </span>
                  ) : rule.status === "rejected" ? (
                    <button
                      type="button"
                      onClick={() =>
                        ruleStatusMutation.mutate({ ruleId: rule.id, status: "approved" })
                      }
                      className="rounded-full bg-surface px-2.5 py-1 text-[10px] font-medium text-muted hover:text-ink"
                    >
                      Descartada
                    </button>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() =>
                          ruleStatusMutation.mutate({ ruleId: rule.id, status: "approved" })
                        }
                        className="rounded-full bg-lime px-2.5 py-1 text-[10px] font-semibold text-ink"
                      >
                        Aprobar
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          ruleStatusMutation.mutate({ ruleId: rule.id, status: "rejected" })
                        }
                        className="rounded-full border border-border bg-card px-2 py-1 text-[10px] font-medium text-muted hover:text-ink"
                      >
                        No
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Tus carruseles */}
      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-bold tracking-tight text-ink">Tus carruseles</h2>
          {projects.length > 0 && (
            <span className="inline-flex items-center gap-1 text-sm text-muted">
              {projects.length} {projects.length === 1 ? "proyecto" : "proyectos"}
              <ArrowRight className="size-3.5" />
            </span>
          )}
        </div>

        {projects.length === 0 ? (
          <div className="rounded-panel border border-dashed border-border bg-card p-8 text-center text-sm text-muted">
            Escribe una idea arriba y pulsa <strong className="text-ink">Generar</strong> para crear tu primer carrusel renderizado en PNG.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {projects.map((proj, idx) => (
              <div
                key={proj.id}
                className="group relative space-y-2.5"
              >
                <Link
                  href={`/studio/${proj.id}`}
                  className="block space-y-2.5 focus:outline-none"
                >
                  <div
                    className={`relative flex h-44 items-center justify-center gap-2 overflow-hidden rounded-panel p-4 transition-transform group-hover:-translate-y-1 ${
                      CARD_BG_CLASSES[idx % CARD_BG_CLASSES.length]
                    }`}
                  >
                    {(proj.previewUrls && proj.previewUrls.length > 0
                      ? proj.previewUrls
                      : [null, null]
                    ).map((url, i) =>
                      url ? (
                        <img
                          key={`${url}-${i}`}
                          src={mediaUrl(url) ?? undefined}
                          alt=""
                          className="h-32 w-24 rounded-xl border border-cream/80 object-cover shadow-md transition-transform group-hover:scale-[1.03]"
                          style={{
                            transform: `rotate(${i === 0 ? -5 : i === 2 ? 5 : 0}deg)`,
                          }}
                        />
                      ) : (
                        <div
                          key={i}
                          className="h-28 w-20 rounded-xl bg-cream/75 shadow"
                        />
                      ),
                    )}
                  </div>
                  <div>
                    <p className="truncate pr-7 text-sm font-semibold text-ink">
                      {proj.title}
                    </p>
                    <p className="text-xs text-muted">
                      {proj.slidesCount} diapositivas · {proj.brandKit?.name ?? "MiEstudio"}
                      {proj.status === "generating" ? " · Generando…" : ""}
                    </p>
                  </div>
                </Link>
                <button
                  type="button"
                  title="Mover carrusel a la papelera"
                  disabled={deleteProjectMutation.isPending}
                  onClick={(e) => {
                    e.preventDefault();
                    deleteProjectMutation.mutate(proj.id);
                  }}
                  className="absolute right-2.5 top-2.5 grid size-8 place-items-center rounded-full bg-cream/85 text-ink opacity-0 shadow-sm transition-opacity hover:bg-pink group-hover:opacity-100"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Selector de clip de biblioteca */}
      <AnimatePresence>
        {pickerOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[2px]"
            onClick={() => setPickerOpen(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="w-full max-w-2xl rounded-panel border border-border bg-cream p-6 shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between">
                <h3 className="text-lg font-bold text-ink">Adjuntar clip de tu biblioteca</h3>
                <button
                  type="button"
                  onClick={() => setPickerOpen(false)}
                  className="grid size-8 place-items-center rounded-full bg-surface text-ink"
                >
                  <X className="size-4" />
                </button>
              </div>
              {!libraryData || libraryData.items.length === 0 ? (
                <p className="mt-4 text-sm text-muted">
                  Aún no hay videos en tu biblioteca. Puedes generar igual y añadiremos tarjetas gráficas limpias.
                </p>
              ) : (
                <div className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-4">
                  {libraryData.items.map((clip) => (
                    <button
                      key={clip.id}
                      type="button"
                      onClick={() => {
                        setAttachedClip(clip);
                        setPickerOpen(false);
                      }}
                      className="overflow-hidden rounded-xl border border-border bg-card text-left hover:border-ink"
                    >
                      <div className="aspect-[3/4] bg-surface">
                        {clip.thumbUrl && (
                          <img
                            src={mediaUrl(clip.thumbUrl) ?? undefined}
                            alt={clip.title}
                            className="h-full w-full object-cover"
                          />
                        )}
                      </div>
                      <p className="truncate p-2 text-xs font-medium text-ink">
                        {clip.title}
                      </p>
                    </button>
                  ))}
                </div>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <TemplateGalleryModal
        open={galleryOpen}
        selectedId={selectedTemplate?.id}
        onClose={() => setGalleryOpen(false)}
        onSelect={(tpl) => {
          setSelectedTemplate(tpl);
          setStyleName(tpl.styleName);
          if (tpl.format === "4:5" || tpl.format === "1:1" || tpl.format === "9:16") {
            setFormat(tpl.format);
          }
          if (tpl.definition.slide_count) {
            setSlideCount(Math.max(3, Math.min(10, tpl.definition.slide_count)));
          }
          toast.success(`Plantilla aplicada: ${tpl.name}`);
        }}
      />
    </div>
  );
}
