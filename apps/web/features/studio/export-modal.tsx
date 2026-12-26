"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  Check,
  Download,
  FileText,
  ImageIcon,
  Loader2,
  Presentation,
  X,
} from "lucide-react";

import {
  exportProjectPdfUrl,
  exportProjectPngUrl,
  mediaUrl,
  type ProjectDetail,
} from "@/lib/api";
import { exportProjectToEditablePptx } from "./export-pptx";

type ExportFormat = "png" | "pdf" | "pptx";

export function ExportModal({
  open,
  onClose,
  project,
}: {
  open: boolean;
  onClose: () => void;
  project: ProjectDetail;
}) {
  const [format, setFormat] = useState<ExportFormat>("pptx");
  const [selectedIds, setSelectedIds] = useState<string[]>(() =>
    project.slides.map((s) => s.id),
  );
  const [exporting, setExporting] = useState(false);

  const toggleSlide = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  };

  const toggleAll = () => {
    if (selectedIds.length === project.slides.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(project.slides.map((s) => s.id));
    }
  };

  const handleExport = async () => {
    if (selectedIds.length === 0) {
      toast.error("Selecciona al menos una diapositiva.");
      return;
    }
    setExporting(true);
    try {
      if (format === "png") {
        window.location.href = exportProjectPngUrl(project.id, selectedIds);
        toast.success("Descargando imágenes PNG (ZIP)…");
      } else if (format === "pdf") {
        window.location.href = exportProjectPdfUrl(project.id, selectedIds);
        toast.success("Descargando PDF para LinkedIn…");
      } else {
        const subset = project.slides.filter((s) => selectedIds.includes(s.id));
        const filename = await exportProjectToEditablePptx(project, subset);
        toast.success(`Exportado ${filename}. Impórtalo en Canva para editar cada elemento.`);
      }
      onClose();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Error al exportar.");
    } finally {
      setExporting(false);
    }
  };

  const FORMAT_OPTIONS: Array<{
    id: ExportFormat;
    label: string;
    subtitle: string;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    { id: "png", label: "PNG", subtitle: "Imágenes individuales", icon: ImageIcon },
    { id: "pdf", label: "PDF", subtitle: "Formato para LinkedIn", icon: FileText },
    {
      id: "pptx",
      label: "PPTX para Canva",
      subtitle: "Editable en Canva",
      icon: Presentation,
    },
  ];

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
          className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 p-4 backdrop-blur-[2px]"
        >
          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 12 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 12 }}
            transition={{ duration: 0.2 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-2xl rounded-panel border border-border bg-cream p-6 shadow-2xl sm:p-7"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-2xl font-bold text-ink">Exportar carrusel</h2>
                <p className="mt-1 text-sm text-muted">
                  Elige el formato de exportación para tu contenido
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Cerrar"
                className="grid size-8 place-items-center rounded-full bg-surface text-ink hover:bg-border"
              >
                <X className="size-4" />
              </button>
            </div>

            <div className="mt-6 space-y-2.5">
              <p className="text-sm font-semibold text-ink">Formato de exportación</p>
              <div className="grid gap-3 sm:grid-cols-3">
                {FORMAT_OPTIONS.map(({ id, label, subtitle, icon: Icon }) => {
                  const active = format === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setFormat(id)}
                      className={`relative flex flex-col items-start rounded-2xl border-2 p-4 text-left transition-colors ${
                        active
                          ? "border-pink-strong bg-lime-soft"
                          : "border-border bg-card hover:border-ink/40"
                      }`}
                    >
                      <span
                        className={`absolute right-3 top-3 grid size-5 place-items-center rounded-full border ${
                          active
                            ? "border-lime bg-lime text-ink"
                            : "border-pink-strong/60 bg-cream"
                        }`}
                      >
                        {active && <Check className="size-3" strokeWidth={3} />}
                      </span>
                      <Icon className="size-5 text-ink" />
                      <p className="mt-3 text-sm font-bold text-ink">{label}</p>
                      <p className="text-xs text-muted">{subtitle}</p>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="mt-6 space-y-3">
              <div className="flex items-center justify-between">
                <p className="text-sm font-semibold text-ink">
                  Diapositivas ({selectedIds.length} de {project.slides.length} seleccionadas)
                </p>
                <button
                  type="button"
                  onClick={toggleAll}
                  className="text-xs font-medium text-muted hover:text-ink"
                >
                  {selectedIds.length === project.slides.length
                    ? "Quitar todas"
                    : "Seleccionar todas"}
                </button>
              </div>

              <div className="grid grid-cols-3 gap-2.5 sm:grid-cols-6">
                {project.slides.map((slide, idx) => {
                  const checked = selectedIds.includes(slide.id);
                  return (
                    <button
                      key={slide.id}
                      type="button"
                      onClick={() => toggleSlide(slide.id)}
                      className={`relative aspect-[4/5] overflow-hidden rounded-xl border-2 transition-all ${
                        checked
                          ? "border-lime opacity-100"
                          : "border-transparent opacity-50 grayscale"
                      }`}
                    >
                      {slide.renderUrl && (
                        <img
                          src={mediaUrl(slide.renderUrl) ?? undefined}
                          alt={`${idx + 1}. ${slide.label}`}
                          className="h-full w-full object-cover"
                        />
                      )}
                      {checked && (
                        <span className="absolute bottom-1.5 right-1.5 grid size-5 place-items-center rounded-full bg-lime text-ink shadow">
                          <Check className="size-3" strokeWidth={3} />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="mt-7 flex items-center justify-between gap-3">
              <button
                type="button"
                onClick={onClose}
                className="rounded-full border border-border bg-card px-5 py-2.5 text-sm font-medium text-ink hover:bg-surface"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={exporting || selectedIds.length === 0}
                onClick={() => void handleExport()}
                className="inline-flex items-center gap-2 rounded-full bg-lime px-6 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02] disabled:opacity-50"
              >
                {exporting ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <Download className="size-4" />
                )}
                Exportar
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
