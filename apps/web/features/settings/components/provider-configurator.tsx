"use client";

import { useMemo } from "react";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Cloud,
  Cpu,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  PlugZap,
  Save,
  Trash2,
} from "lucide-react";

import type {
  ClassifiedModel,
  ProviderCatalogItem,
  ProviderTestResult,
} from "@/lib/api";
import {
  Combobox,
  ComboboxCollection,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxGroup,
  ComboboxInput,
  ComboboxItem,
  ComboboxLabel,
  ComboboxList,
  ComboboxSeparator,
} from "@/components/ui/combobox";
import { CAPABILITIES } from "../constants";

interface ProviderConfiguratorProps {
  activeProfile: "local" | "cloud" | "hybrid";
  capability: string;
  saveAsSlot: "primary" | "fallback";
  providers: ProviderCatalogItem[];
  activeProvider: ProviderCatalogItem | undefined;
  apiUrl: string;
  apiKeyInput: string;
  showKey: boolean;
  selectedModel: string;
  testResult: ProviderTestResult | null;
  testing: boolean;
  saving: boolean;
  onSelectCapability: (capKey: string, slot: "primary" | "fallback") => void;
  onProviderChange: (providerId: string) => void;
  onApiUrlChange: (url: string) => void;
  onApiKeyChange: (key: string) => void;
  onToggleShowKey: () => void;
  onModelChange: (modelId: string) => void;
  onTest: () => void;
  onDeleteKey: (providerId: string) => void;
  onSave: () => void;
}

export function ProviderConfigurator({
  activeProfile,
  capability,
  saveAsSlot,
  providers,
  activeProvider,
  apiUrl,
  apiKeyInput,
  showKey,
  selectedModel,
  testResult,
  testing,
  saving,
  onSelectCapability,
  onProviderChange,
  onApiUrlChange,
  onApiKeyChange,
  onToggleShowKey,
  onModelChange,
  onTest,
  onDeleteKey,
  onSave,
}: ProviderConfiguratorProps) {
  const displayModels: ClassifiedModel[] = useMemo(() => {
    if (testResult && testResult.models.length > 0) {
      return testResult.models;
    }
    const suggested = activeProvider?.suggestedModels[capability] ?? [];
    const list: ClassifiedModel[] = suggested.map((id) => ({
      id,
      label: id,
      compatible: true,
      reason: "Sugerido (pulsa Probar para traer la lista real)",
    }));
    if (selectedModel && !list.some((m) => m.id === selectedModel)) {
      list.unshift({
        id: selectedModel,
        label: selectedModel,
        compatible: true,
        reason: "Configurado actualmente",
      });
    }
    return list;
  }, [testResult, activeProvider, capability, selectedModel]);

  const compatibleModels = displayModels.filter((m) => m.compatible);
  const incompatibleModels = displayModels.filter((m) => !m.compatible);
  const chosenModelMeta = displayModels.find((m) => m.id === selectedModel);
  const activeCapMeta = CAPABILITIES.find((c) => c.key === capability) ?? CAPABILITIES[0];

  const localProviders = providers.filter((p) => p.kind === "local");
  const cloudProviders = providers.filter((p) => p.kind === "cloud");

  const providerGroups = useMemo(
    () =>
      [
        { label: "Proveedores locales (sin clave API)", items: localProviders },
        { label: "Proveedores en la nube (API)", items: cloudProviders },
      ].filter((g) => g.items.length > 0),
    [localProviders, cloudProviders],
  );

  const modelGroups = useMemo(
    () =>
      [
        { label: `Aptos para ${activeCapMeta.label}`, items: compatibleModels },
        { label: `No sirven para ${activeCapMeta.label}`, items: incompatibleModels },
      ].filter((g) => g.items.length > 0),
    [activeCapMeta.label, compatibleModels, incompatibleModels],
  );

  const providerSupportsCap = activeProvider?.capabilities.includes(capability) ?? true;

  return (
    <section className="rounded-panel border-2 border-ink/15 bg-card p-5 shadow-sm sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-ink">Conectar y probar proveedor</h2>
          <p className="text-sm text-muted">
            1) Elige la tarea · 2) Selecciona proveedor · 3) Pon la API key y pulsa{" "}
            <strong className="text-ink">Probar</strong> · 4) Elige el modelo y guarda.
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-full border border-border bg-cream p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => onSelectCapability(capability, "primary")}
            className={`rounded-full px-3 py-1 transition-colors ${
              saveAsSlot === "primary" ? "bg-ink text-cream" : "text-muted hover:text-ink"
            }`}
          >
            Principal
          </button>
          <button
            type="button"
            onClick={() => onSelectCapability(capability, "fallback")}
            className={`rounded-full px-3 py-1 transition-colors ${
              saveAsSlot === "fallback" ? "bg-ink text-cream" : "text-muted hover:text-ink"
            }`}
          >
            Respaldo
          </button>
        </div>
      </div>

      {/* Paso 1: Selector de capacidad */}
      <div className="mt-5 flex flex-wrap gap-2">
        {CAPABILITIES.map(({ key, label, icon: Icon }) => {
          const active = capability === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => onSelectCapability(key, saveAsSlot)}
              className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition-colors ${
                active
                  ? "bg-lime font-semibold text-ink shadow-sm"
                  : "border border-border bg-cream text-ink/80 hover:bg-surface"
              }`}
            >
              <Icon className="size-4" />
              {label}
            </button>
          );
        })}
      </div>

      <div className="mt-6 space-y-5 rounded-2xl border border-border bg-cream/70 p-5">
        {/* Paso 2: Select con TODOS los proveedores */}
        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <label htmlFor="provider-select" className="text-sm font-semibold text-ink">
              Proveedor para «{activeCapMeta.label}»
            </label>
            {activeProvider?.docsUrl && (
              <a
                href={activeProvider.docsUrl}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-ink"
              >
                Obtener clave / docs
                <ExternalLink className="size-3" />
              </a>
            )}
          </div>

          <Combobox
            items={providerGroups}
            value={activeProvider ?? null}
            onValueChange={(next: ProviderCatalogItem | null) => {
              if (next) onProviderChange(next.id);
            }}
            itemToStringLabel={(p: ProviderCatalogItem) => p.name}
            itemToStringValue={(p: ProviderCatalogItem) => p.name}
            isItemEqualToValue={(a: ProviderCatalogItem, b: ProviderCatalogItem) => a.id === b.id}
          >
            <ComboboxInput id="provider-select" placeholder="Busca o elige un proveedor…" />
            <ComboboxContent>
              <ComboboxEmpty>No hay proveedores con ese nombre.</ComboboxEmpty>
              <ComboboxList>
                {(group: { label: string; items: ProviderCatalogItem[] }, idx: number) => (
                  <ComboboxGroup key={group.label} items={group.items}>
                    {idx > 0 && <ComboboxSeparator />}
                    <ComboboxLabel>{group.label}</ComboboxLabel>
                    <ComboboxCollection>
                      {(p: ProviderCatalogItem) => {
                        const ok = p.capabilities.includes(capability);
                        return (
                          <ComboboxItem key={p.id} value={p}>
                            <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
                              <span className="truncate font-medium">{p.name}</span>
                              <span className="flex shrink-0 items-center gap-1 text-[10px]">
                                {p.hasKey && (
                                  <span className="rounded-full bg-lime-soft px-2 py-0.5 font-semibold text-ink">
                                    Clave
                                  </span>
                                )}
                                {!ok && (
                                  <span className="rounded-full bg-pink/70 px-2 py-0.5 font-medium text-ink">
                                    No ideal
                                  </span>
                                )}
                              </span>
                            </div>
                          </ComboboxItem>
                        );
                      }}
                    </ComboboxCollection>
                  </ComboboxGroup>
                )}
              </ComboboxList>
            </ComboboxContent>
          </Combobox>

          {activeProvider && (
            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted">
              <span className="inline-flex items-center gap-1 rounded-full bg-surface px-2.5 py-0.5 font-medium text-ink">
                {activeProvider.kind === "local" ? (
                  <Cpu className="size-3" />
                ) : (
                  <Cloud className="size-3" />
                )}
                {activeProvider.kind === "local" ? "Local" : "Nube"}
              </span>
              <span>{activeProvider.description}</span>
              {!providerSupportsCap && (
                <span className="inline-flex items-center gap-1 rounded-full bg-pink px-2.5 py-0.5 font-semibold text-ink">
                  <AlertTriangle className="size-3" />
                  No suele ofrecer modelos para {activeCapMeta.label}
                </span>
              )}
              {activeProfile === "local" && activeProvider.kind === "cloud" && (
                <span className="inline-flex items-center gap-1 rounded-full bg-pink px-2.5 py-0.5 font-semibold text-ink">
                  <AlertTriangle className="size-3" />
                  Estás en modo Local
                </span>
              )}
            </div>
          )}
        </div>

        {/* Paso 3: Endpoint API */}
        {activeProvider && (
          <div className="space-y-1.5">
            <label htmlFor="api-url" className="text-sm font-semibold text-ink">
              URL de la API / Endpoint
            </label>
            <input
              id="api-url"
              value={apiUrl}
              onChange={(e) => onApiUrlChange(e.target.value)}
              placeholder={activeProvider.defaultBaseUrl}
              className="w-full rounded-xl border border-border bg-card px-3.5 py-2.5 font-mono text-xs text-ink focus:border-ink focus:outline-none"
            />
          </div>
        )}

        {/* Paso 3b: API Key + Botón Probar al lado (antes de guardar) */}
        {activeProvider && (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label htmlFor="api-key" className="text-sm font-semibold text-ink">
                {activeProvider.requiresApiKey || activeProvider.envKey
                  ? `API Key (${activeProvider.envKey ?? "opcional"})`
                  : "Autenticación"}
              </label>
              {activeProvider.hasKey && activeProvider.envKey && (
                <div className="flex items-center gap-2 text-xs">
                  <span className="rounded-full bg-lime-soft px-2.5 py-0.5 font-mono font-medium text-ink">
                    Guardada: {activeProvider.maskedKey}
                  </span>
                  <button
                    type="button"
                    onClick={() => onDeleteKey(activeProvider.id)}
                    className="inline-flex items-center gap-1 text-muted hover:text-destructive"
                    title="Eliminar clave guardada"
                  >
                    <Trash2 className="size-3.5" /> Quitar
                  </button>
                </div>
              )}
            </div>

            <div className="flex flex-col gap-2.5 sm:flex-row">
              {activeProvider.requiresApiKey || activeProvider.envKey ? (
                <div className="relative flex-1">
                  <KeyRound className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
                  <input
                    id="api-key"
                    type={showKey ? "text" : "password"}
                    value={apiKeyInput}
                    onChange={(e) => onApiKeyChange(e.target.value)}
                    placeholder={
                      activeProvider.hasKey
                        ? "Clave guardada en servidor (escribe una nueva para probar o reemplazar)"
                        : `Pega tu ${activeProvider.envKey ?? "API key"} aquí`
                    }
                    className="w-full rounded-xl border border-border bg-card py-2.5 pl-9 pr-10 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-ink focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={onToggleShowKey}
                    aria-label={showKey ? "Ocultar clave" : "Mostrar clave"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
                  >
                    {showKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
              ) : (
                <div className="flex flex-1 items-center gap-2 rounded-xl border border-dashed border-border bg-surface/60 px-3.5 py-2.5 text-xs text-ink/80">
                  <Cpu className="size-4 shrink-0" />
                  No requiere API key: se conecta directamente a tu servicio local.
                </div>
              )}

              <button
                type="button"
                disabled={testing}
                onClick={onTest}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-ink px-5 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.01] disabled:opacity-60"
              >
                {testing ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <PlugZap className="size-4" />
                )}
                {testing ? "Probando…" : "Probar"}
              </button>
            </div>

            {testResult && (
              <div
                className={`mt-2 flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs ${
                  testResult.ok
                    ? "border-lime bg-lime-soft text-ink"
                    : "border-pink-strong bg-pink/45 text-ink"
                }`}
              >
                {testResult.ok ? (
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0" />
                ) : (
                  <AlertCircle className="mt-0.5 size-4 shrink-0" />
                )}
                <span>{testResult.message}</span>
              </div>
            )}
          </div>
        )}

        {/* Paso 4: Select de modelos clasificados (aptos vs no sirven) */}
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="model-select" className="text-sm font-semibold text-ink">
              Modelo para «{activeCapMeta.label}»
            </label>
            <div className="flex flex-wrap gap-1.5 text-[11px] font-medium">
              <span className="rounded-full bg-lime-soft px-2.5 py-0.5 text-ink">
                {compatibleModels.length} compatibles
              </span>
              {testResult && incompatibleModels.length > 0 && (
                <span className="rounded-full bg-pink/60 px-2.5 py-0.5 text-ink">
                  {incompatibleModels.length} no sirven para esta tarea
                </span>
              )}
            </div>
          </div>

          <Combobox
            items={modelGroups}
            value={chosenModelMeta ?? null}
            onValueChange={(next: ClassifiedModel | null) => {
              onModelChange(next ? next.id : "");
            }}
            itemToStringLabel={(m: ClassifiedModel) => m.id}
            itemToStringValue={(m: ClassifiedModel) => m.id}
            isItemEqualToValue={(a: ClassifiedModel, b: ClassifiedModel) => a.id === b.id}
          >
            <ComboboxInput
              id="model-select"
              showClear
              placeholder={
                displayModels.length === 0
                  ? "Pulsa «Probar» para cargar los modelos disponibles"
                  : "Busca o elige un modelo…"
              }
              className="font-mono text-xs"
            />
            <ComboboxContent>
              <ComboboxEmpty>No encontramos modelos con ese texto.</ComboboxEmpty>
              <ComboboxList>
                {(group: { label: string; items: ClassifiedModel[] }, idx: number) => (
                  <ComboboxGroup key={group.label} items={group.items}>
                    {idx > 0 && <ComboboxSeparator />}
                    <ComboboxLabel>{group.label}</ComboboxLabel>
                    <ComboboxCollection>
                      {(m: ClassifiedModel) => (
                        <ComboboxItem key={m.id} value={m}>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span className="truncate font-mono text-xs font-semibold">
                                {m.id}
                              </span>
                              {!m.compatible && (
                                <span className="shrink-0 rounded-full bg-pink/75 px-2 py-0.5 text-[10px] font-semibold text-ink">
                                  No apto
                                </span>
                              )}
                            </div>
                            <p className="truncate text-[11px] text-muted">{m.reason}</p>
                          </div>
                        </ComboboxItem>
                      )}
                    </ComboboxCollection>
                  </ComboboxGroup>
                )}
              </ComboboxList>
            </ComboboxContent>
          </Combobox>

          {chosenModelMeta && !chosenModelMeta.compatible && (
            <p className="inline-flex items-center gap-1.5 rounded-lg bg-pink/50 px-3 py-1.5 text-xs font-medium text-ink">
              <AlertTriangle className="size-3.5 shrink-0" />
              Este modelo no es adecuado para {activeCapMeta.label}: {chosenModelMeta.reason}.
            </p>
          )}

          <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-center">
            <input
              value={selectedModel}
              onChange={(e) => onModelChange(e.target.value)}
              placeholder="O escribe manualmente el ID exacto del modelo"
              className="flex-1 rounded-xl border border-border bg-card px-3 py-2 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-ink focus:outline-none"
            />
            <button
              type="button"
              disabled={saving || !selectedModel.trim()}
              onClick={onSave}
              className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-lime px-6 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02] disabled:opacity-50"
            >
              {saving ? <Loader2 className="size-4 animate-spin" /> : <Save className="size-4" />}
              Guardar configuración
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
