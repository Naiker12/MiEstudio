"use client";

import { Suspense, useState, type ReactNode } from "react";
import { Menu } from "lucide-react";

import { IntroSplash } from "@/components/motion/intro-splash";
import { BrandLogo } from "./brand-logo";
import { CommandPalette } from "./command-palette";
import { Sidebar } from "./sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen w-full bg-cream text-ink">
      {/* Barra lateral fija en escritorio */}
      <div className="sticky top-0 hidden h-screen lg:block">
        <Suspense fallback={<aside className="h-full w-[232px] border-r border-border bg-sidebar" />}>
          <Sidebar />
        </Suspense>
      </div>

      {/* Cajón móvil */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-ink/30 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 h-full shadow-2xl">
            <Suspense fallback={<aside className="h-full w-[232px] border-r border-border bg-sidebar" />}>
              <Sidebar
                onNavigate={() => setMobileOpen(false)}
                onClose={() => setMobileOpen(false)}
              />
            </Suspense>
          </div>
        </div>
      )}

      {/* Contenido principal */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-border bg-cream/90 px-4 py-3 backdrop-blur-md lg:hidden">
          <BrandLogo />
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Abrir navegación"
            className="grid size-9 place-items-center rounded-xl border border-border bg-card text-ink hover:bg-surface"
          >
            <Menu className="size-4" />
          </button>
        </header>

        <main className="mx-auto w-full max-w-[1380px] flex-1 px-5 py-6 sm:px-8 sm:py-8">
          {children}
        </main>
      </div>
      <CommandPalette />
      <IntroSplash />
    </div>
  );
}
