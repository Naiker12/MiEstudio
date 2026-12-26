"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertCircle,
  AlertTriangle,
  AudioLines,
  Check,
  CheckCircle2,
  Cloud,
  Cpu,
  DatabaseBackup,
  ExternalLink,
  Eye,
  EyeOff,
  ImageIcon,
  KeyRound,
  Loader2,
  MessageSquareText,
  PlugZap,
  Save,
  Search,
  Shield,
  Trash2,
} from "lucide-react";

import {
  createDatabaseBackup,
  deleteProviderKey,
  fetchSettings,
  formatBytes,
  testProviderConnection,
  updateSettings,
  type ClassifiedModel,
  type ProviderCatalogItem,
  type ProviderTestResult,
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

const CAPABILITIES: Array<{
  key: string;
  label: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { key: "text", label: "Texto & Guiones", hint: "Guiones, etiquetas y cambios por texto", icon: MessageSquareText },
  { key: "vision", label: "Visión & Reconocimiento", hint: "Describir fotogramas de video", icon: Eye },
  { key: "embed", label: "Búsqueda semántica", hint: "Vectores para buscar por idea", icon: Search },
  { key: "transcribe", label: "Transcripción de audio", hint: "Convertir voz a texto en español", icon: AudioLines },
  { key: "image", label: "Generación de imágenes", hint: "Fondos y visuales cuando falte clip", icon: ImageIcon },
];

const PROFILE_LABELS: Record<"local" | "cloud" | "hybrid", string> = {
  local: "Local",
  cloud: "Nube",
  hybrid: "Mixto",
};

const PROVIDER_ALIASES: Record<string, string> = {
  google: "gemini",
  claude: "anthropic",
};

function parseProviderAndModel(spec: string | undefined): { providerId: string; modelId: string } {
  if (!spec || !spec.includes("/")) {
    return { providerId: "ollama", modelId: spec ?? "" };
  }
  const idx = spec.indexOf("/");
  const raw = spec.slice(0, idx).toLowerCase();
  return { providerId: PROVIDER_ALIASES[raw] ?? raw, modelId: spec.slice(idx + 1) };
}

export function SettingsStudio() {
  const queryClient = useQueryClient();

  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["settings"],
    queryFn: fetchSettings,
  });

  const [capability, setCapability] = useState("text");
  const [saveAsSlot, setSaveAsSlot] = useState<"primary" | "fallback">("primary");
  const [providerOverride, setProviderOverride] = useState<string | null>(null);
  const [apiUrlOverride, setApiUrlOverride] = useState<string | null>(null);
  const [modelOverride, setModelOverride] = useState<string | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [testResult, setTestResult] = useState<ProviderTestResult | null>(null);
  const [testing, setTesting] = useState(false);

  const providers = useMemo(() => data?.providers ?? [], [data]);
  const activeProfile = data?.profile ?? "hybrid";
  const allowCloudFrames = data?.privacy.allowCloudForVideoFrames ?? false;
  const savedCapabilities = useMemo(() => data?.capabilities ?? {}, [data]);
  const backups = data?.backups ?? [];

  const savedSpec = savedCapabilities[capability]?.[saveAsSlot];
  const savedParsed = parseProviderAndModel(savedSpec);

  const selectedProviderId = providerOverride ?? savedParsed.providerId;
  const activeProvider: ProviderCatalogItem | undefined = useMemo(
    () =>
      providers.find((p) => p.id === selectedProviderId) ??
      providers.find((p) => p.capabilities.includes(capability)) ??
      providers[0],
    [providers, selectedProviderId, capability],
  );

  const apiUrl = apiUrlOverride ?? activeProvider?.baseUrl ?? "";
  const selectedModel =
    modelOverride ??
    (activeProvider?.id === savedParsed.providerId
      ? savedParsed.modelId
      : (activeProvider?.suggestedModels[capability]?.[0] ?? ""));

  const loadCapabilityIntoForm = (capKey: string, slot: "primary" | "fallback" = "primary") => {
    setCapability(capKey);
    setSaveAsSlot(slot);
    setProviderOverride(null);
    setApiUrlOverride(null);
    setModelOverride(null);
    setTestResult(null);
    setApiKeyInput("");
  };

  const handleProviderChange = (newId: string) => {
    setProviderOverride(newId);
    setApiUrlOverride(null);
    setModelOverride(null);
    setTestResult(null);
    setApiKeyInput("");
  };

  const handleTest = async () => {
    if (!activeProvider) return;
    setTesting(true);
    setTestResult(null);
    try {
      const result = await testProviderConnection({
        providerId: activeProvider.id,
        capability,
        apiKey: apiKeyInput.trim() || undefined,
        baseUrl: apiUrl.trim() || undefined,
      });
      setTestResult(result);
      if (result.ok) {
        const firstCompatible = result.models.find((m) => m.compatible);
        if (firstCompatible && !result.models.some((m) => m.id === selectedModel && m.compatible)) {
          setModelOverride(firstCompatible.id);
        }
        toast.success("Conexión verificada correctamente.");
      } else {
        toast.error(result.message);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo probar el proveedor.");
    } finally {
      setTesting(false);
    }
  };

  const saveMutation = useMutation({
    mutationFn: updateSettings,
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      void queryClient.invalidateQueries({ queryKey: ["health"] });
      setApiKeyInput("");
      toast.success(updated.message ?? "Configuración guardada.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo guardar.");
    },
  });

  const deleteKeyMutation = useMutation({
    mutationFn: (providerId: string) => deleteProviderKey(providerId),
    onSuccess: (updated) => {
      queryClient.setQueryData(["settings"], updated);
      setApiKeyInput("");
      toast.success(updated.message ?? "Clave eliminada.");
    },
  });

  const backupMutation = useMutation({
    mutationFn: createDatabaseBackup,
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
      toast.success(res.message ?? `Respaldo creado: ${res.filename} (${formatBytes(res.size)})`);
    },
      onError: (err) => toast.error(err instanceof Error ? err.message : "No se pudo crear la copia de seguridad."),
  });

  // Modelos a mostrar en el select: reales si ya probó, si no sugeridos de referencia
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
    () => [
      { label: "Proveedores locales (sin clave API)", items: localProviders },
      { label: "Proveedores en la nube (API)", items: cloudProviders },
    ].filter((g) => g.items.length > 0),
    [localProviders, cloudProviders],
  );

  const modelGroups = useMemo(
    () => [
      { label: `Aptos para ${activeCapMeta.label}`, items: compatibleModels },
      { label: `No sirven para ${activeCapMeta.label}`, items: incompatibleModels },
    ].filter((g) => g.items.length > 0),
    [activeCapMeta.label, compatibleModels, incompatibleModels],
  );

  const providerSupportsCap = activeProvider?.capabilities.includes(capability) ?? true;

  const handleSaveProvider = () => {
    if (!activeProvider) return;
    if (!selectedModel.trim()) {
      toast.error("Selecciona un modelo antes de guardar.");
      return;
    }
    const existingCap = savedCapabilities[capability] ?? {};
    const newRef = `${activeProvider.id}/${selectedModel.trim()}`;
    saveMutation.mutate({
      providerConfig: {
        providerId: activeProvider.id,
        apiKey: apiKeyInput.trim() || undefined,
        baseUrl: apiUrl.trim() || undefined,
      },
      capabilities: {
        [capability]: {
          primary: saveAsSlot === "primary" ? newRef : existingCap.primary,
          fallback: saveAsSlot === "fallback" ? newRef : existingCap.fallback,
        },
      },
    });
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-ink">Ajustes</h1>
          <p className="mt-1 text-sm text-muted">
            Elige cualquier proveedor local o en la nube, prueba tu conexión y selecciona el modelo compatible antes de guardar.
          </p>
        </div>
      </header>

      {/* Modo global: Local / Nube / Mixto */}
      <section className="rounded-panel border border-border bg-card p-5 sm:p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-base font-semibold text-ink">Modo de procesamiento</h2>
            <p className="mt-0.5 text-sm text-muted">
              Define si prefieres correr todo en tu PC, usar APIs en la nube o combinar ambos.
            </p>
          </div>
          <div className="flex gap-2">
            {(["local", "cloud", "hybrid"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                disabled={saveMutation.isPending || isLoading}
                onClick={() => saveMutation.mutate({ profile: mode })}
                className={`rounded-xl px-5 py-2 text-sm font-medium transition-colors disabled:opacity-60 ${
                  activeProfile === mode
                    ? "bg-lime font-semibold text-ink"
                    : "border border-border bg-cream text-ink/75 hover:bg-surface"
                }`}
              >
                {PROFILE_LABELS[mode]}
              </button>
            ))}
          </div>
        </div>
      </section>

      {isLoading ? (
        <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" />
          Cargando proveedores y modelos…
        </div>
      ) : isError ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-panel border border-pink-strong/60 bg-pink/35 p-6 text-sm text-ink">
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 size-5 shrink-0" />
            <div>
              <p className="font-semibold">No pudimos cargar tus ajustes</p>
              <p className="mt-0.5 text-ink/80">
                Verifica que el servicio local de MiEstudio esté activo y pulsa Reintentar.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            className="rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream"
          >
            Reintentar
          </button>
        </div>
      ) : (
        <>
          {/* CONFIGURADOR INTERACTIVO UNIFICADO */}
          <section className="rounded-panel border-2 border-ink/15 bg-card p-5 shadow-sm sm:p-7">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-bold text-ink">
                  Conectar y probar proveedor
                </h2>
                <p className="text-sm text-muted">
                  1) Elige la tarea · 2) Selecciona proveedor · 3) Pon la API key y pulsa <strong className="text-ink">Probar</strong> · 4) Elige el modelo y guarda.
                </p>
              </div>
              <div className="flex items-center gap-1 rounded-full border border-border bg-cream p-1 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => loadCapabilityIntoForm(capability, "primary")}
                  className={`rounded-full px-3 py-1 transition-colors ${
                    saveAsSlot === "primary" ? "bg-ink text-cream" : "text-muted hover:text-ink"
                  }`}
                >
                  Principal
                </button>
                <button
                  type="button"
                  onClick={() => loadCapabilityIntoForm(capability, "fallback")}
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
                    onClick={() => loadCapabilityIntoForm(key, saveAsSlot)}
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
                    if (next) handleProviderChange(next.id);
                  }}
                  itemToStringLabel={(p: ProviderCatalogItem) => p.name}
                  itemToStringValue={(p: ProviderCatalogItem) => p.name}
                  isItemEqualToValue={(a: ProviderCatalogItem, b: ProviderCatalogItem) => a.id === b.id}
                >
                  <ComboboxInput
                    id="provider-select"
                    placeholder="Busca o elige un proveedor…"
                  />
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
                      {activeProvider.kind === "local" ? <Cpu className="size-3" /> : <Cloud className="size-3" />}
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
                    onChange={(e) => {
                      setApiUrlOverride(e.target.value);
                      setTestResult(null);
                    }}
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
                          onClick={() => deleteKeyMutation.mutate(activeProvider.id)}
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
                          onChange={(e) => {
                            setApiKeyInput(e.target.value);
                            setTestResult(null);
                          }}
                          placeholder={
                            activeProvider.hasKey
                              ? "Clave guardada en servidor (escribe una nueva para probar o reemplazar)"
                              : `Pega tu ${activeProvider.envKey ?? "API key"} aquí`
                          }
                          className="w-full rounded-xl border border-border bg-card py-2.5 pl-9 pr-10 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-ink focus:outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => setShowKey((v) => !v)}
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
                      onClick={() => void handleTest()}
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

                  {/* Resultado real de la prueba */}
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
                    setModelOverride(next ? next.id : "");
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
                                  <p className="truncate text-[11px] text-muted">
                                    {m.reason}
                                  </p>
                                </div>
                              </ComboboxItem>
                            )}
                          </ComboboxCollection>
                        </ComboboxGroup>
                      )}
                    </ComboboxList>
                  </ComboboxContent>
                </Combobox>

                {/* Advertencia si elige un modelo no compatible */}
                {chosenModelMeta && !chosenModelMeta.compatible && (
                  <p className="inline-flex items-center gap-1.5 rounded-lg bg-pink/50 px-3 py-1.5 text-xs font-medium text-ink">
                    <AlertTriangle className="size-3.5 shrink-0" />
                    Este modelo no es adecuado para {activeCapMeta.label}: {chosenModelMeta.reason}.
                  </p>
                )}

                {/* Input manual rápido para modelos nuevos o servidores custom */}
                <div className="flex flex-col gap-2 pt-1 sm:flex-row sm:items-center">
                  <input
                    value={selectedModel}
                    onChange={(e) => setModelOverride(e.target.value)}
                    placeholder="O escribe manualmente el ID exacto del modelo"
                    className="flex-1 rounded-xl border border-border bg-card px-3 py-2 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-ink focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={saveMutation.isPending || !selectedModel.trim()}
                    onClick={handleSaveProvider}
                    className="inline-flex shrink-0 items-center justify-center gap-2 rounded-full bg-lime px-6 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02] disabled:opacity-50"
                  >
                    {saveMutation.isPending ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Save className="size-4" />
                    )}
                    Guardar configuración
                  </button>
                </div>
              </div>
            </div>
          </section>

          {/* Resumen clicable de las 5 capacidades guardadas */}
          <section className="space-y-3">
            <h2 className="text-lg font-bold text-ink">Configuración actual por tarea</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {CAPABILITIES.map(({ key, label, hint, icon: Icon }) => {
                const cfg = savedCapabilities[key];
                const isSelected = capability === key;
                const parsedPrimary = parseProviderAndModel(cfg?.primary);
                const provObj = providers.find((p) => p.id === parsedPrimary.providerId);
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => loadCapabilityIntoForm(key, "primary")}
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
                          {provObj.kind === "local" ? "Local" : provObj.hasKey ? "Nube ✓" : "Sin clave"}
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
        </>
      )}

      {/* Privacidad + copia de seguridad */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="flex flex-col justify-between gap-4 rounded-panel border border-border bg-card p-6 sm:flex-row sm:items-center">
          <div className="flex items-start gap-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-surface text-ink">
              <Shield className="size-4" />
            </span>
            <div>
              <h2 className="text-base font-semibold text-ink">
                Permitir enviar fotogramas a la nube
              </h2>
              <p className="text-sm text-muted">
                Desactívalo para mantener los fotogramas de tus videos dentro de tu equipo.
              </p>
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={allowCloudFrames}
            disabled={saveMutation.isPending || isLoading}
            onClick={() =>
              saveMutation.mutate({ allowCloudForVideoFrames: !allowCloudFrames })
            }
            className={`relative h-8 w-14 shrink-0 rounded-full p-1 transition-colors disabled:opacity-60 ${
              allowCloudFrames ? "bg-lime" : "bg-surface"
            }`}
          >
            <span
              className={`block size-6 rounded-full bg-cream shadow transition-transform ${
                allowCloudFrames ? "translate-x-6" : "translate-x-0"
              }`}
            />
          </button>
        </section>

        <section className="rounded-panel border border-border bg-card p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <DatabaseBackup className="size-4 text-ink" />
              <h2 className="text-base font-semibold text-ink">Copia de seguridad</h2>
            </div>
            <button
              type="button"
              disabled={backupMutation.isPending}
              onClick={() => backupMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-2 text-xs font-medium text-cream hover:opacity-90 disabled:opacity-60"
            >
              {backupMutation.isPending ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : null}
              Crear respaldo ahora
            </button>
          </div>
          <p className="mt-1 text-xs text-muted">
            Guarda un respaldo completo de tu biblioteca sin cerrar la aplicación.
          </p>
          {backups.length > 0 && (
            <ul className="mt-3 space-y-1.5 text-xs">
              {backups.slice(0, 3).map((b) => (
                <li
                  key={b.filename}
                  className="flex items-center justify-between rounded-xl border border-border bg-cream px-3 py-1.5"
                >
                  <code className="truncate font-mono text-ink">{b.filename}</code>
                  <span className="shrink-0 text-muted">{formatBytes(b.size)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
