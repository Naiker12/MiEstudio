"use client";

import Link from "next/link";
import type { InputHTMLAttributes, HTMLAttributes } from "react";
import { motion } from "motion/react";
import {
  CheckCircle2,
  Folder,
  Loader2,
  Play,
  Settings2,
  Upload,
  Video,
} from "lucide-react";

import { formatBytes } from "@/lib/api";

const FAN_VARIANTS = {
  left: {
    idle: { rotate: -12, x: 0, y: 0, scale: 1 },
    over: { rotate: -20, x: -16, y: -10, scale: 1.04 },
  },
  center: {
    idle: { rotate: 0, x: 0, y: 0, scale: 1 },
    over: { rotate: 0, x: 0, y: -14, scale: 1.07 },
  },
  right: {
    idle: { rotate: 12, x: 0, y: 0, scale: 1 },
    over: { rotate: 20, x: 16, y: -10, scale: 1.04 },
  },
} as const;

interface DropZonePanelProps {
  rootProps: HTMLAttributes<HTMLDivElement>;
  inputProps: InputHTMLAttributes<HTMLInputElement>;
  isDragActive: boolean;
  hasSession: boolean;
  leadFileLabel: string;
  totalBytes: number;
  isUploading: boolean;
  isPickingFolder: boolean;
  onOpenFiles: () => void;
  onOpenFolderPicker: () => void;
}

export function DropZonePanel({
  rootProps,
  inputProps,
  isDragActive,
  hasSession,
  leadFileLabel,
  totalBytes,
  isUploading,
  isPickingFolder,
  onOpenFiles,
  onOpenFolderPicker,
}: DropZonePanelProps) {
  return (
    <motion.div layout transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }} className="space-y-4">
      <div
        {...rootProps}
        className={`relative flex cursor-pointer flex-col items-center justify-center rounded-panel border-2 border-dashed p-7 text-center transition-colors duration-200 ${
          isDragActive
            ? "border-ink bg-pink-strong/75"
            : "border-pink-strong bg-pink hover:bg-pink/90"
        } ${hasSession ? "min-h-[380px]" : "min-h-[430px]"}`}
      >
        <input {...inputProps} />

        <div
          className={`relative mb-6 flex items-center justify-center ${
            hasSession ? "h-32 w-52 scale-[0.82]" : "h-44 w-72"
          }`}
        >
          <motion.div
            variants={FAN_VARIANTS.left}
            animate={isDragActive ? "over" : "idle"}
            transition={{ duration: 0.2 }}
            className="absolute left-3 h-36 w-28 rounded-2xl border border-pink-strong/50 bg-pink-strong/65 p-3 shadow-sm"
          >
            <div className="flex h-14 items-center justify-center rounded-xl border border-ink/20 bg-pink/60">
              <Video className="size-6 text-ink" />
            </div>
            <div className="mt-2.5 h-3 w-full rounded bg-cream/70" />
            <div className="mt-1.5 h-3 w-2/3 rounded bg-cream/60" />
          </motion.div>

          <motion.div
            variants={FAN_VARIANTS.center}
            animate={isDragActive ? "over" : "idle"}
            transition={{ duration: 0.2 }}
            className="relative z-10 h-40 w-32 rounded-2xl border border-border bg-cream p-3 shadow-md"
          >
            <div className="flex h-16 items-center justify-center rounded-xl bg-surface">
              <Play className="size-6 text-ink" />
            </div>
            <div className="mt-3 h-2.5 w-full rounded-full bg-surface" />
            <div className="mt-1.5 h-2.5 w-4/5 rounded-full bg-surface" />
            <div className="mt-2.5 h-4 w-12 rounded-full bg-surface" />
          </motion.div>

          <motion.div
            variants={FAN_VARIANTS.right}
            animate={isDragActive ? "over" : "idle"}
            transition={{ duration: 0.2 }}
            className="absolute right-3 h-36 w-28 rounded-2xl border border-ink/10 bg-lime p-3 shadow-sm"
          >
            <div className="flex h-14 items-center justify-center rounded-xl bg-lime-soft">
              <Upload className="size-6 text-ink" />
            </div>
            <div className="mt-2.5 h-3 w-full rounded bg-ink/15" />
            <div className="mt-1.5 h-3 w-3/4 rounded bg-ink/10" />
          </motion.div>
        </div>

        {hasSession ? (
          <>
            <p className="max-w-[230px] break-words text-sm font-bold text-ink">
              {leadFileLabel}
            </p>
            <p className="mt-0.5 text-xs font-medium text-ink/70">
              {formatBytes(totalBytes)}
            </p>
            <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-cream/80 px-2.5 py-0.5 text-xs font-medium text-ink">
              <CheckCircle2 className="size-3.5 text-emerald-700" />
              Archivo subido
            </span>
            <p className="mt-3 text-xs text-ink/70">Arrastra más videos aquí</p>
          </>
        ) : (
          <>
            <h2 className="text-xl font-bold text-ink">
              {isDragActive ? "Suéltalos aquí" : "Arrastra tus videos aquí"}
            </h2>
            <p className="mt-1.5 max-w-xs text-sm text-ink/75">
              o haz clic para explorar tus archivos (MP4, MOV, WEBM, hasta 2 GB)
            </p>
          </>
        )}

        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            onOpenFiles();
          }}
          disabled={isUploading}
          className="mt-5 rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.02] disabled:opacity-60"
        >
          {isUploading ? "Subiendo…" : "Seleccionar archivos"}
        </button>
      </div>

      <div className="space-y-2">
        <p className="text-xs font-medium text-muted">O importa desde:</p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={isPickingFolder || isUploading}
            onClick={onOpenFolderPicker}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3.5 py-2 text-xs font-medium text-ink hover:bg-surface disabled:opacity-60"
          >
            {isPickingFolder ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <Folder className="size-3.5" />
            )}
            {hasSession ? "Carpeta" : "Carpeta de mi computador"}
          </button>
          <Link
            href="/settings"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3.5 py-2 text-xs font-medium text-ink/75 hover:bg-surface"
          >
            <Settings2 className="size-3.5" />
            {hasSession ? "Conexiones" : "Configurar conexiones"}
          </Link>
        </div>
      </div>
    </motion.div>
  );
}
