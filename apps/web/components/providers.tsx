"use client";

import { useState, type ReactNode } from "react";
import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "motion/react";
import { Toaster, toast } from "sonner";

const NETWORK_ERROR_RE =
  /failed to fetch|networkerror|load failed|cors|econnrefused|502|503|504/i;

function formatApiError(error: unknown): { id: string; title: string; description: string } {
  const raw = error instanceof Error ? error.message : String(error ?? "");
  if (NETWORK_ERROR_RE.test(raw)) {
    return {
      id: "api-connection-error",
      title: "Sin conexión con tu estudio local",
      description:
        "No pudimos conectar con el servicio local. Asegúrate de que MiEstudio esté encendido e inténtalo de nuevo.",
    };
  }
  return {
    id: `api-error:${raw.slice(0, 48)}`,
    title: "No se pudo completar la solicitud",
    description: raw || "Ocurrió un error inesperado al consultar el servidor.",
  };
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(() => {
    const client = new QueryClient({
      queryCache: new QueryCache({
        onError: (error) => {
          const info = formatApiError(error);
          toast.error(info.title, {
            id: info.id,
            description: info.description,
            action: {
              label: "Reintentar",
              onClick: () => {
                void client.invalidateQueries();
              },
            },
          });
        },
      }),
      defaultOptions: {
        queries: {
          staleTime: 10_000,
          refetchOnWindowFocus: false,
          retry: 1,
        },
      },
    });
    return client;
  });

  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        {children}
        <Toaster
          position="top-right"
          closeButton
          expand={false}
          visibleToasts={3}
          toastOptions={{
            duration: 5000,
            classNames: {
              toast:
                "!rounded-2xl !border !border-ink/15 !bg-cream !text-ink !shadow-[0_14px_38px_-14px_rgba(43,39,35,0.28)] !font-sans",
              title: "!text-sm !font-semibold !text-ink",
              description: "!text-xs !text-ink/75",
              actionButton:
                "!rounded-full !bg-ink !px-3 !py-1.5 !text-xs !font-medium !text-cream hover:!bg-ink/90",
              cancelButton:
                "!rounded-full !bg-surface !px-3 !py-1.5 !text-xs !font-medium !text-ink",
              closeButton:
                "!border-ink/15 !bg-cream !text-ink hover:!bg-surface",
              error: "!border-pink-strong/70 !bg-[#fdf1fa]",
              success: "!border-ink/15 !bg-lime-soft",
              warning: "!border-ink/15 !bg-[#fff6d6]",
              info: "!border-lavender/60 !bg-[#f3effb]",
            },
          }}
        />
      </MotionConfig>
    </QueryClientProvider>
  );
}
