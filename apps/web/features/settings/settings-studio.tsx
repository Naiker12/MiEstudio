"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { AlertCircle, Loader2 } from "lucide-react";

import {
  createDatabaseBackup,
  deleteProviderKey,
  fetchSettings,
  fetchSystemCapabilities,
  fetchSystemRequirements,
  formatBytes,
  reindexLibrary,
  testProviderConnection,
  triggerWatchScan,
  updateSettings,
  type ProviderCatalogItem,
  type ProviderTestResult,
} from "@/lib/api";
import { PROFILE_LABELS, parseProviderAndModel } from "./constants";
import { ProviderConfigurator } from "./components/provider-configurator";
import { CapabilitiesSummary } from "./components/capabilities-summary";
import { PrivacyBackupPanel } from "./components/privacy-backup-panel";
import { WatcherRequirementsPanel } from "./components/watcher-requirements-panel";
import { ConnectionsPanel } from "./components/connections-panel";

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
  const [watchDirDraft, setWatchDirDraft] = useState<string | null>(null);
  const [scanningWatch, setScanningWatch] = useState(false);

  const {
    data: requirements,
    refetch: refetchRequirements,
    isFetching: checkingReqs,
  } = useQuery({
    queryKey: ["system-requirements"],
    queryFn: fetchSystemRequirements,
  });

  const { data: capabilities } = useQuery({
    queryKey: ["system-capabilities"],
    queryFn: fetchSystemCapabilities,
  });

  const reindexMutation = useMutation({
    mutationFn: reindexLibrary,
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["system-capabilities"] });
      toast.success(res.message ?? "Biblioteca reindexada correctamente.");
    },
    onError: (err) =>
      toast.error(err instanceof Error ? err.message : "No se pudo reindexar."),
  });

  const providers = useMemo(() => data?.providers ?? [], [data]);
  const activeProfile = data?.profile ?? "hybrid";
  const allowCloudFrames = data?.privacy.allowCloudForVideoFrames ?? false;
  const savedCapabilities = useMemo(() => data?.capabilities ?? {}, [data]);
  const backups = data?.backups ?? [];
  const watchDirValue = watchDirDraft ?? data?.watchDir ?? "";
  const watcher = data?.watcher;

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
        if (
          firstCompatible &&
          !result.models.some((m) => m.id === selectedModel && m.compatible)
        ) {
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

  const handleScanWatchNow = async () => {
    setScanningWatch(true);
    try {
      const res = await triggerWatchScan();
      if (!res.ok) {
        toast.error(res.error ?? "No se pudo escanear la carpeta.");
      } else if (!res.enabled) {
        toast.info("Primero guarda una ruta de carpeta vigilada.");
      } else if (res.imported > 0) {
        toast.success(`Se encolaron ${res.imported} videos nuevos.`);
        void queryClient.invalidateQueries({ queryKey: ["assets"] });
      } else {
        toast.info("Sin videos nuevos por importar.");
      }
      void queryClient.invalidateQueries({ queryKey: ["settings"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Error al escanear carpeta.");
    } finally {
      setScanningWatch(false);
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
      toast.success(
        res.message ?? `Respaldo creado: ${res.filename} (${formatBytes(res.size)})`,
      );
    },
    onError: (err) =>
      toast.error(
        err instanceof Error ? err.message : "No se pudo crear la copia de seguridad.",
      ),
  });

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
          <ProviderConfigurator
            activeProfile={activeProfile}
            capability={capability}
            saveAsSlot={saveAsSlot}
            providers={providers}
            activeProvider={activeProvider}
            apiUrl={apiUrl}
            apiKeyInput={apiKeyInput}
            showKey={showKey}
            selectedModel={selectedModel}
            testResult={testResult}
            testing={testing}
            saving={saveMutation.isPending}
            onSelectCapability={loadCapabilityIntoForm}
            onProviderChange={handleProviderChange}
            onApiUrlChange={(url) => {
              setApiUrlOverride(url);
              setTestResult(null);
            }}
            onApiKeyChange={(key) => {
              setApiKeyInput(key);
              setTestResult(null);
            }}
            onToggleShowKey={() => setShowKey((v) => !v)}
            onModelChange={(modelId) => setModelOverride(modelId)}
            onTest={() => void handleTest()}
            onDeleteKey={(pid) => deleteKeyMutation.mutate(pid)}
            onSave={handleSaveProvider}
          />
          <CapabilitiesSummary
            selectedCapability={capability}
            savedCapabilities={savedCapabilities}
            providers={providers}
            onSelect={(capKey) => loadCapabilityIntoForm(capKey, "primary")}
          />
        </>
      )}

      <PrivacyBackupPanel
        allowCloudFrames={allowCloudFrames}
        isLoading={isLoading}
        savingPrivacy={saveMutation.isPending}
        backups={backups}
        creatingBackup={backupMutation.isPending}
        onToggleCloudFrames={() =>
          saveMutation.mutate({ allowCloudForVideoFrames: !allowCloudFrames })
        }
        onCreateBackup={() => backupMutation.mutate()}
      />

      <WatcherRequirementsPanel
        watchDirValue={watchDirValue}
        watcher={watcher}
        savingWatchDir={saveMutation.isPending}
        scanningWatch={scanningWatch}
        requirements={requirements}
        capabilities={capabilities}
        checkingReqs={checkingReqs}
        reindexing={reindexMutation.isPending}
        onWatchDirChange={(value) => setWatchDirDraft(value)}
        onSaveWatchDir={() =>
          saveMutation.mutate(
            { watchDir: watchDirValue.trim() },
            { onSuccess: () => setWatchDirDraft(null) },
          )
        }
        onScanWatchNow={() => void handleScanWatchNow()}
        onRecheckRequirements={() => void refetchRequirements()}
        onReindexLibrary={() => reindexMutation.mutate()}
      />

      <ConnectionsPanel />
    </div>
  );
}
