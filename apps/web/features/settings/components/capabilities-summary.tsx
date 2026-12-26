"use client";

import { Check } from "lucide-react";

import type { ProviderCatalogItem } from "@/lib/api";
import { CAPABILITIES, parseProviderAndModel } from "../constants";

interface CapabilitiesSummaryProps {
  selectedCapability: string;
  savedCapabilities: Record<string, { primary?: string; fallback?: string }>;
  providers: ProviderCatalogItem[];
  onSelect: (capKey: string) => void;
}

export function CapabilitiesSummary({
  selectedCapability,
  savedCapabilities,
  providers,
  onSelect,
}: CapabilitiesSummaryProps) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold text-ink">Configuración actual por tarea</h2>
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {CAPABILITIES.map(({ key, label, hint, icon: Icon }) => {
          const cfg = savedCapabilities[key];
          const isSelected = selectedCapability === key;
          const parsedPrimary = parseProviderAndModel(cfg?.primary);
          const provObj = providers.find((p) => p.id === parsedPrimary.providerId);
          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelect(key)}
              className={`rounded-panel border p-5 text-left transition-all ${
                isSelected
                  ? "border-ink bg-lime-soft/50"
                  : "border-border bg-card hover:border-ink/40"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-2 text-ink">
                  <Icon className="size-4" />
                  <h3 className="text-sm font-bold">{label}</h3>
                </span>
                {provObj && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-surface px-2 py-0.5 text-[10px] font-semibold text-ink">
                    {provObj.kind === "local"
                      ? "Local"
                      : provObj.hasKey
                        ? "Nube ✓"
                        : "Sin clave"}
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-muted">{hint}</p>
              <dl className="mt-3 space-y-1.5 text-xs">
                <div>
                  <dt className="text-muted">Principal</dt>
                  <dd className="truncate font-mono text-ink">
                    {cfg?.primary ?? "sin configurar"}
                  </dd>
                </div>
                <div>
                  <dt className="text-muted">Respaldo</dt>
                  <dd className="truncate font-mono text-ink/75">
                    {cfg?.fallback ?? "ninguno"}
                  </dd>
                </div>
              </dl>
              {isSelected && (
                <span className="mt-3 inline-flex items-center gap-1 text-[11px] font-semibold text-ink">
                  <Check className="size-3.5" /> Editando arriba
                </span>
              )}
            </button>
          );
        })}
      </div>
    </section>
  );
}
