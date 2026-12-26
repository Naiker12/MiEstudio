"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Command } from "cmdk";
import {
  Clapperboard,
  Copy,
  DatabaseBackup,
  Folder,
  Home,
  Search,
  Settings,
  Upload,
  WandSparkles,
} from "lucide-react";
import { toast } from "sonner";

import { createDatabaseBackup } from "@/lib/api";

const COMMAND_ITEMS = [
  { href: "/inicio", label: "Ir a Inicio", group: "Navegación", icon: Home },
  { href: "/import", label: "Importar videos", group: "Navegación", icon: Upload },
  { href: "/library", label: "Abrir Biblioteca", group: "Navegación", icon: Clapperboard },
  { href: "/search", label: "Buscar clips", group: "Navegación", icon: Search },
  { href: "/collections", label: "Abrir Colecciones", group: "Navegación", icon: Folder },
  { href: "/duplicates", label: "Revisar Duplicados", group: "Navegación", icon: Copy },
  { href: "/studio", label: "Ir a Estudio de carruseles", group: "Navegación", icon: WandSparkles },
  { href: "/settings", label: "Abrir Ajustes", group: "Navegación", icon: Settings },
] as const;

export function CommandPalette() {
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-ink/40 px-4 pt-[14vh] backdrop-blur-[2px]"
      onClick={() => setOpen(false)}
    >
      <div
        className="w-full max-w-lg overflow-hidden rounded-panel border border-border bg-cream shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <Command className="flex flex-col">
          <div className="flex items-center gap-2.5 border-b border-border px-4 py-3">
            <Search className="size-4 text-muted" />
            <Command.Input
              autoFocus
              placeholder="Escribe un comando o sección…"
              className="flex-1 bg-transparent text-sm text-ink placeholder:text-muted focus:outline-none"
            />
            <kbd className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted">
              ESC
            </kbd>
          </div>
          <Command.List className="max-h-72 overflow-y-auto p-2">
            <Command.Empty className="py-6 text-center text-sm text-muted">
              No se encontraron comandos.
            </Command.Empty>
            <Command.Group
              heading="Navegación"
              className="[&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted"
            >
              {COMMAND_ITEMS.map(({ href, label, icon: Icon }) => (
                <Command.Item
                  key={href}
                  value={label}
                  onSelect={() => {
                    setOpen(false);
                    router.push(href);
                  }}
                  className="flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-ink aria-selected:bg-lime"
                >
                  <Icon className="size-4" />
                  <span>{label}</span>
                </Command.Item>
              ))}
            </Command.Group>
            <Command.Group
              heading="Acciones rápidas"
              className="mt-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-[11px] [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted"
            >
              <Command.Item
                value="Crear copia de seguridad respaldo biblioteca"
                onSelect={() => {
                  setOpen(false);
                  void createDatabaseBackup()
                    .then((res) => toast.success(res.message ?? `Respaldo creado: ${res.filename}`))
                    .catch((err) =>
                      toast.error(
                        err instanceof Error ? err.message : "No se pudo crear el respaldo.",
                      ),
                    );
                }}
                className="flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-ink aria-selected:bg-lime"
              >
                <DatabaseBackup className="size-4" />
                <span>Crear copia de seguridad</span>
              </Command.Item>
            </Command.Group>
          </Command.List>
        </Command>
      </div>
    </div>
  );
}
