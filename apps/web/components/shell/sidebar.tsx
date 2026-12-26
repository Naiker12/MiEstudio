"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  CalendarDays,
  Clapperboard,
  Cloud,
  Copy,
  Film,
  Folder,
  Home,
  Search,
  Settings,
  Sun,
  Upload,
  WandSparkles,
  X,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { fetchBrandKits, fetchDuplicates, mediaUrl } from "@/lib/api";
import { spring } from "@/components/motion/presets";
import { BrandLogo } from "./brand-logo";

const NAV_ITEMS = [
  { href: "/inicio", label: "Inicio", icon: Home },
  { href: "/import", label: "Importar", icon: Upload },
  { href: "/library", label: "Biblioteca", icon: Clapperboard },
  { href: "/search", label: "Buscar", icon: Search },
  { href: "/collections", label: "Colecciones", icon: Folder },
  { href: "/duplicates", label: "Duplicados", icon: Copy },
  { href: "/studio", label: "Estudio", icon: WandSparkles },
  { href: "/broll", label: "B-roll", icon: Film },
  { href: "/calendar", label: "Calendario", icon: CalendarDays },
] as const;

const PREVIEW_BRANDS = [
  { id: "cafe-sol", label: "Café Sol", icon: Sun, tint: "bg-amber-100 text-amber-600" },
  { id: "taller-nube", label: "Taller Nube", icon: Cloud, tint: "bg-indigo-100 text-indigo-500" },
] as const;

export function Sidebar({
  className,
  onNavigate,
  onClose,
}: {
  className?: string;
  onNavigate?: () => void;
  onClose?: () => void;
}) {
  const pathname = usePathname();
  const { data: dupState } = useQuery({
    queryKey: ["duplicates"],
    queryFn: fetchDuplicates,
    staleTime: 30_000,
    retry: false,
  });
  const { data: brandsData } = useQuery({
    queryKey: ["brand-kits"],
    queryFn: fetchBrandKits,
    staleTime: 60_000,
    retry: false,
  });
  const dupCount = dupState?.openCount ?? 0;
  const brandItems = brandsData?.items ?? [];

  const isActive = (href: string) =>
    pathname === href || pathname.startsWith(`${href}/`);

  return (
    <aside
      className={cn(
        "flex h-full w-[232px] shrink-0 flex-col border-r border-border bg-sidebar px-3.5 py-5",
        className,
      )}
    >
      <div className="mb-5 flex items-center justify-between px-2">
        <Link href="/inicio" onClick={onNavigate} className="focus:outline-none">
          <BrandLogo />
        </Link>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Cerrar navegación"
            className="rounded-lg p-1.5 text-muted hover:bg-sidebar-accent hover:text-ink lg:hidden"
          >
            <X className="size-4" />
          </button>
        )}
      </div>

      <button
        type="button"
        onClick={() => {
          window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true }));
        }}
        className="mb-4 flex items-center justify-between rounded-xl border border-border bg-cream/80 px-3 py-2 text-xs text-muted transition-colors hover:border-ink/40 hover:text-ink"
      >
        <span className="inline-flex items-center gap-2">
          <Search className="size-3.5" />
          Ir rápido…
        </span>
        <kbd className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px]">Ctrl K</kbd>
      </button>

      <nav className="flex flex-1 flex-col gap-1" aria-label="Navegación principal">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = isActive(href);
          return (
            <Link
              key={href}
              href={href}
              onClick={onNavigate}
              className={cn(
                "relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] transition-colors",
                active
                  ? "font-semibold text-ink"
                  : "font-medium text-ink/80 hover:bg-sidebar-accent hover:text-ink",
              )}
            >
              {active && (
                <motion.span
                  layoutId="sidebar-active-pill"
                  transition={spring}
                  className="absolute inset-0 -z-0 rounded-xl bg-lime shadow-[0_1px_0_rgba(43,39,35,0.06)]"
                />
              )}
              <Icon className="relative z-10 size-[18px] shrink-0" strokeWidth={active ? 2.2 : 1.8} />
              <span className="relative z-10 flex-1">{label}</span>
              {href === "/duplicates" && dupCount > 0 && (
                <span className="relative z-10 grid min-w-5 place-items-center rounded-full bg-pink px-1.5 py-0.5 font-mono text-[11px] font-semibold text-ink">
                  {dupCount}
                </span>
              )}
            </Link>
          );
        })}

        <div className="mt-7 px-3">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-[11px] font-semibold tracking-wider text-muted uppercase">
              Marcas
            </p>
            <Link
              href="/brands"
              onClick={onNavigate}
              className="text-[11px] font-medium text-muted hover:text-ink hover:underline"
            >
              Gestionar
            </Link>
          </div>
          <div className="flex flex-col gap-1">
            {brandItems.length > 0 ? (
              brandItems.slice(0, 4).map((kit) => (
                <Link
                  key={kit.id}
                  href="/brands"
                  onClick={onNavigate}
                  className="flex items-center gap-2.5 rounded-xl px-2 py-2 text-sm font-medium text-ink/75 hover:bg-sidebar-accent hover:text-ink"
                  title="Editar kit de marca"
                >
                  <span
                    className="grid size-6 shrink-0 place-items-center overflow-hidden rounded-lg text-[10px] font-bold text-ink"
                    style={{ backgroundColor: kit.primaryColor }}
                  >
                    {kit.logoUrl ? (
                      <img
                        src={mediaUrl(kit.logoUrl) ?? undefined}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      kit.name.slice(0, 1).toUpperCase()
                    )}
                  </span>
                  <span className="truncate">{kit.name}</span>
                </Link>
              ))
            ) : (
              PREVIEW_BRANDS.map(({ id, label, icon: Icon, tint }) => (
                <Link
                  key={id}
                  href="/brands"
                  onClick={onNavigate}
                  className="flex items-center gap-2.5 rounded-xl px-2 py-2 text-sm font-medium text-ink/75 hover:bg-sidebar-accent hover:text-ink"
                >
                  <span className={cn("grid size-6 place-items-center rounded-lg", tint)}>
                    <Icon className="size-3.5" />
                  </span>
                  <span>{label}</span>
                </Link>
              ))
            )}
          </div>
        </div>
      </nav>

      <div className="mt-auto border-t border-border pt-3">
        <Link
          href="/settings"
          onClick={onNavigate}
          className={cn(
            "relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] transition-colors",
            isActive("/settings")
              ? "font-semibold text-ink"
              : "font-medium text-ink/80 hover:bg-sidebar-accent hover:text-ink",
          )}
        >
          {isActive("/settings") && (
            <motion.span
              layoutId="sidebar-active-pill"
              transition={spring}
              className="absolute inset-0 -z-0 rounded-xl bg-lime"
            />
          )}
          <Settings className="relative z-10 size-[18px] shrink-0" strokeWidth={isActive("/settings") ? 2.2 : 1.8} />
          <span className="relative z-10">Ajustes</span>
        </Link>
      </div>
    </aside>
  );
}
