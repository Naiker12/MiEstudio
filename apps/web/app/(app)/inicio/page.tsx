"use client";

import { useSyncExternalStore } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  Clapperboard,
  Copy,
  Database,
  Film,
  Folder,
  Loader2,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
  Upload,
  WandSparkles,
} from "lucide-react";

import {
  fetchAssets,
  fetchCollections,
  fetchDuplicates,
  fetchHealth,
  fetchProjects,
} from "@/lib/api";
import { item, list } from "@/components/motion/presets";
import { Typewriter } from "@/components/motion/typewriter";

const QUICK_ACTIONS = [
  {
    href: "/import",
    title: "Importar videos",
    description: "Sube tus clips con miniaturas y progreso en tiempo real.",
    icon: Upload,
    tone: "bg-pink/35 border-pink-strong/30",
    badge: "En vivo",
  },
  {
    href: "/library",
    title: "Biblioteca",
    description: "Explora escenas, etiquetas editables y vistas previas de tu archivo.",
    icon: Clapperboard,
    tone: "bg-lavender/25 border-lavender/40",
    badge: "Clips",
  },
  {
    href: "/collections",
    title: "Colecciones",
    description: "Organiza tu material en carpetas manuales o reglas automáticas.",
    icon: Folder,
    tone: "bg-lime-soft/65 border-lime/60",
    badge: "Drag & Drop",
  },
  {
    href: "/studio",
    title: "Estudio de carruseles",
    description: "Convierte una idea en diapositivas listas para PNG, PDF y PPTX.",
    icon: WandSparkles,
    tone: "bg-card border-border",
    badge: "Canva PPTX",
  },
] as const;

const emptySubscribe = () => () => {};

export default function InicioPage() {
  const isMounted = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );
  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const { data: assetsData } = useQuery({
    queryKey: ["inicio-assets-count"],
    queryFn: () => fetchAssets({ limit: 1 }),
    enabled: Boolean(data),
    staleTime: 30_000,
    retry: false,
  });

  const { data: collectionsData } = useQuery({
    queryKey: ["inicio-collections-count"],
    queryFn: fetchCollections,
    enabled: Boolean(data),
    staleTime: 30_000,
    retry: false,
  });

  const { data: projectsData } = useQuery({
    queryKey: ["inicio-projects-count"],
    queryFn: fetchProjects,
    enabled: Boolean(data),
    staleTime: 30_000,
    retry: false,
  });

  const { data: duplicatesData } = useQuery({
    queryKey: ["duplicates"],
    queryFn: fetchDuplicates,
    enabled: Boolean(data),
    staleTime: 30_000,
    retry: false,
  });

  const collectionsTotal =
    (collectionsData?.manual?.length ?? 0) + (collectionsData?.smart?.length ?? 0);

  return (
    <motion.div
      variants={list}
      initial="hidden"
      animate="show"
      className="space-y-7"
    >
      {/* Hero neo-estudio MiEstudio */}
      <motion.section
        variants={item}
        className="relative overflow-hidden rounded-panel bg-lime p-7 sm:p-9"
      >
        {/* Detalles geométricos que evocan el logo de MiEstudio */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-12 right-12 h-28 w-72 -rotate-[28deg] rounded-full bg-lavender/45"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-10 -bottom-10 h-24 w-64 rotate-[24deg] rounded-full bg-pink/60"
        />

        <div className="relative z-10 flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-ink px-3 py-1 text-xs font-medium text-cream">
              <Sparkles className="size-3.5 text-lime" />
              MiEstudio · Local-first
            </span>

            <h1 className="mt-4 text-3xl font-bold tracking-tight text-ink sm:text-4xl">
              <Typewriter text="Bienvenido a MiEstudio" speed={26} />
            </h1>

            <p className="mt-2.5 text-base leading-relaxed text-ink/80">
              Tu espacio creativo para organizar videos, detectar escenas, buscar por idea con
              búsqueda inteligente y crear carruseles listos para exportar a PNG, PDF y PPTX para Canva.
            </p>

            <div className="mt-6 flex flex-wrap gap-3">
              <Link
                href="/import"
                className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.02]"
              >
                <Upload className="size-4" />
                Importar videos
              </Link>
              <Link
                href="/studio"
                className="inline-flex items-center gap-2 rounded-full border border-ink/20 bg-cream/90 px-5 py-2.5 text-sm font-medium text-ink transition-colors hover:bg-cream"
              >
                <WandSparkles className="size-4" />
                Abrir Estudio
              </Link>
              <Link
                href="/search"
                className="inline-flex items-center gap-2 rounded-full border border-ink/15 bg-cream/65 px-4 py-2.5 text-sm font-medium text-ink transition-colors hover:bg-cream"
              >
                <Search className="size-4" />
                Buscar
              </Link>
            </div>
          </div>

          {/* Resumen rápido de tu estudio */}
          <div className="grid shrink-0 grid-cols-2 gap-3 rounded-card border border-ink/10 bg-cream/92 p-4 shadow-sm backdrop-blur-sm sm:min-w-[260px]">
            <MiniStat
              label="Videos"
              value={isMounted && assetsData ? String(assetsData.total) : "—"}
              href="/library"
            />
            <MiniStat
              label="Carruseles"
              value={isMounted && projectsData ? String(projectsData.items.length) : "—"}
              href="/studio"
            />
            <MiniStat
              label="Colecciones"
              value={isMounted && collectionsData ? String(collectionsTotal) : "—"}
              href="/collections"
            />
            <MiniStat
              label="Duplicados"
              value={isMounted && duplicatesData ? String(duplicatesData.openCount) : "—"}
              href="/duplicates"
              highlight={isMounted && (duplicatesData?.openCount ?? 0) > 0}
            />
          </div>
        </div>
      </motion.section>

      {/* Accesos rápidos */}
      <motion.section variants={item} className="space-y-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-ink">
            ¿Qué quieres hacer hoy?
          </h2>
          <p className="text-sm text-muted">
            Entra directo a cada módulo de MiEstudio
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {QUICK_ACTIONS.map(({ href, title, description, icon: Icon, tone, badge }) => (
            <Link
              key={href}
              href={href}
              className={`group flex flex-col justify-between rounded-card border p-5 transition-transform hover:-translate-y-0.5 ${tone}`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="grid size-10 place-items-center rounded-xl bg-cream text-ink shadow-xs">
                    <Icon className="size-4.5" />
                  </span>
                  <span className="rounded-full bg-cream/85 px-2.5 py-0.5 font-mono text-[10px] font-bold tracking-wide text-ink/75 uppercase">
                    {badge}
                  </span>
                </div>
                <h3 className="mt-4 text-base font-semibold text-ink">{title}</h3>
                <p className="mt-1.5 text-sm leading-snug text-ink/75">
                  {description}
                </p>
              </div>
              <span className="mt-5 inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
                Abrir
                <ArrowRight className="size-3.5 transition-transform group-hover:translate-x-0.5" />
              </span>
            </Link>
          ))}
        </div>
      </motion.section>

      {/* Estado del entorno local */}
      <motion.section variants={item} className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-ink">
              Estado de tu estudio
            </h2>
            <p className="text-sm text-muted">
              Comprobación en tiempo real de tus servicios locales
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Link
              href="/settings"
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-surface"
            >
              Ajustes
              <ArrowRight className="size-3.5" />
            </Link>
            <button
              type="button"
              onClick={() => void refetch()}
              className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-surface"
            >
              {isFetching ? <Loader2 className="size-3.5 animate-spin" /> : null}
              Comprobar
            </button>
          </div>
        </div>

        {isLoading ? (
          <div className="flex items-center gap-3 rounded-card border border-border bg-card p-6 text-sm text-muted">
            <Loader2 className="size-4 animate-spin" />
            Comprobando estado del estudio…
          </div>
        ) : isError ? (
          <div className="flex flex-col gap-3 rounded-card border border-pink-strong/60 bg-pink/30 p-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <AlertCircle className="mt-0.5 size-5 shrink-0 text-ink" />
              <div>
                <p className="font-semibold text-ink">El servicio local no está activo</p>
                <p className="text-sm text-ink/75">
                  Asegúrate de que MiEstudio esté encendido y vuelve a pulsar Comprobar.
                </p>
              </div>
            </div>
          </div>
        ) : data ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatusCard
              icon={Database}
              title="Base de datos local"
              ok={data.database.ok && data.database.virtual_tables_ready}
              detail={data.database.ok ? "Almacenamiento activo" : "Revisar estado"}
              meta={data.database.virtual_tables_ready ? "Índice y búsqueda listos" : "Preparando índice"}
            />
            <StatusCard
              icon={Film}
              title="Motor de video"
              ok={data.ffmpeg.available}
              detail={data.ffmpeg.available ? "Listo para procesar" : "No disponible"}
              meta={
                data.ffmpeg.available
                  ? "Miniaturas y vistas previas activas"
                  : "Instala el componente de video"
              }
            />
            <StatusCard
              icon={Server}
              title="Cola de tareas"
              ok={data.redis.available}
              detail={data.redis.available ? "Conectada" : "Modo local activo"}
              meta={
                data.redis.available
                  ? "Procesamiento en segundo plano"
                  : "Trabajos gestionados en este equipo"
              }
            />
            <StatusCard
              icon={ShieldCheck}
              title="Proveedores y privacidad"
              ok
              detail={`Modo: ${
                data.providers.profile === "local"
                  ? "Local"
                  : data.providers.profile === "cloud"
                    ? "Nube"
                    : "Mixto"
              }`}
              meta={
                data.providers.privacy.allow_cloud_for_video_frames
                  ? "Fotogramas en nube: activo"
                  : "Fotogramas en nube: desactivado"
              }
            />
          </div>
        ) : null}
      </motion.section>
    </motion.div>
  );
}

function MiniStat({
  label,
  value,
  href,
  highlight = false,
}: {
  label: string;
  value: string;
  href: string;
  highlight?: boolean;
}) {
  return (
    <Link
      href={href}
      className={`rounded-xl px-3.5 py-2.5 transition-colors ${
        highlight
          ? "bg-pink/55 hover:bg-pink/75"
          : "bg-surface/75 hover:bg-surface"
      }`}
    >
      <p className="font-mono text-xl font-bold leading-none text-ink">{value}</p>
      <p className="mt-1 flex items-center gap-1 text-xs font-medium text-ink/70">
        {label === "Duplicados" && highlight ? <Copy className="size-3" /> : null}
        {label}
      </p>
    </Link>
  );
}

function StatusCard({
  icon: Icon,
  title,
  ok,
  detail,
  meta,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  ok: boolean;
  detail: string;
  meta: string;
}) {
  return (
    <div className="rounded-card border border-border bg-card p-5">
      <div className="flex items-center justify-between">
        <span className="grid size-9 place-items-center rounded-xl bg-surface text-ink">
          <Icon className="size-4" />
        </span>
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
            ok ? "bg-lime-soft text-ink" : "bg-pink/50 text-ink"
          }`}
        >
          {ok ? <CheckCircle2 className="size-3.5" /> : <AlertCircle className="size-3.5" />}
          {ok ? "Listo" : "Sin conexión"}
        </span>
      </div>
      <h3 className="mt-4 text-sm font-semibold text-ink">{title}</h3>
      <p className="mt-1 text-sm text-ink/85">{detail}</p>
      <p className="mt-1 truncate text-xs text-muted">{meta}</p>
    </div>
  );
}
