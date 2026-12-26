"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { CalendarDays, ChevronLeft, ChevronRight, Loader2, X } from "lucide-react";

import { fetchStudioCalendar, scheduleProject, type CalendarEntry } from "@/lib/api";

function currentMonthKey(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function shiftMonth(ym: string, delta: number): string {
  if (!ym) return currentMonthKey();
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(y, m - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function monthLabel(ym: string): string {
  if (!ym) return "—";
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString("es-ES", {
    month: "long",
    year: "numeric",
  });
}

function buildMonthDays(ym: string): Array<string | null> {
  if (!ym) return [];
  const [y, m] = ym.split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const totalDays = new Date(y, m, 0).getDate();
  const offset = (first.getDay() + 6) % 7; // lunes = 0
  const cells: Array<string | null> = Array.from({ length: offset }, () => null);
  for (let d = 1; d <= totalDays; d += 1) {
    cells.push(`${ym}-${String(d).padStart(2, "0")}`);
  }
  return cells;
}

export function CalendarView() {
  const queryClient = useQueryClient();
  const [month, setMonth] = useState("");
  const [dateDrafts, setDateDrafts] = useState<Record<string, string>>({});

  useEffect(() => {
    const rafId = window.requestAnimationFrame(() => {
      setMonth(currentMonthKey());
    });
    return () => window.cancelAnimationFrame(rafId);
  }, []);

  const { data, isLoading } = useQuery({
    queryKey: ["studio-calendar", month],
    queryFn: () => fetchStudioCalendar(month),
    enabled: Boolean(month),
  });

  const scheduleMutation = useMutation({
    mutationFn: ({ id, date }: { id: string; date: string | null }) =>
      scheduleProject(id, date),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["studio-calendar"] });
      toast.success(res.message ?? "Fecha actualizada.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo programar el carrusel.");
    },
  });

  const scheduled = data?.scheduled ?? [];
  const unscheduled = data?.unscheduled ?? [];
  const byDay = new Map<string, CalendarEntry[]>();
  for (const item of scheduled) {
    if (!item.dateKey) continue;
    const list = byDay.get(item.dateKey) ?? [];
    list.push(item);
    byDay.set(item.dateKey, list);
  }

  const cells = buildMonthDays(month);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="grid size-11 place-items-center rounded-2xl bg-lime text-ink">
            <CalendarDays className="size-5" />
          </span>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink">Calendario</h1>
            <p className="text-sm text-muted">
              Organiza cuándo se publica cada carrusel de tu estudio.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMonth((m) => shiftMonth(m, -1))}
            aria-label="Mes anterior"
            className="grid size-9 place-items-center rounded-full border border-border bg-card text-ink hover:bg-surface"
          >
            <ChevronLeft className="size-4" />
          </button>
          <span className="min-w-[150px] text-center text-sm font-bold capitalize text-ink">
            {monthLabel(month)}
          </span>
          <button
            type="button"
            onClick={() => setMonth((m) => shiftMonth(m, 1))}
            aria-label="Mes siguiente"
            className="grid size-9 place-items-center rounded-full border border-border bg-card text-ink hover:bg-surface"
          >
            <ChevronRight className="size-4" />
          </button>
        </div>
      </header>

      {!month || isLoading ? (
        <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
          <Loader2 className="size-4 animate-spin" /> Cargando calendario…
        </div>
      ) : (
        <section className="rounded-panel border border-border bg-card p-4 sm:p-5">
          <div className="mb-2 grid grid-cols-7 gap-2 text-center text-[11px] font-semibold tracking-wide text-muted uppercase">
            {["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"].map((d) => (
              <span key={d}>{d}</span>
            ))}
          </div>

          <div className="grid grid-cols-7 gap-2">
            {cells.map((day, idx) => {
              if (!day) {
                return <div key={`empty-${idx}`} className="min-h-[86px] rounded-2xl bg-surface/40" />;
              }
              const items = byDay.get(day) ?? [];
              const dayNum = Number(day.slice(-2));
              return (
                <div
                  key={day}
                  className="flex min-h-[96px] flex-col gap-1.5 rounded-2xl border border-border bg-cream p-2"
                >
                  <span className="font-mono text-[11px] font-semibold text-muted">{dayNum}</span>
                  {items.map((item) => (
                    <div
                      key={item.id}
                      className={`group flex items-center justify-between gap-1 rounded-xl px-2 py-1 text-[11px] font-semibold text-ink ${
                        item.status === "published" ? "bg-lime" : "bg-pink"
                      }`}
                    >
                      <Link href={`/studio/${item.id}/publish`} className="truncate hover:underline">
                        {item.title}
                      </Link>
                      {item.status === "scheduled" && (
                        <button
                          type="button"
                          title="Quitar fecha"
                          onClick={() => scheduleMutation.mutate({ id: item.id, date: null })}
                          className="shrink-0 opacity-60 hover:opacity-100"
                        >
                          <X className="size-3" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        </section>
      )}

      <section className="space-y-3 rounded-panel border border-border bg-card p-5">
        <h2 className="text-base font-bold text-ink">Sin fecha asignada</h2>
        {unscheduled.length === 0 ? (
          <p className="text-sm text-muted">
            Todos tus carruseles ya tienen fecha o aún no has creado ninguno en Estudio.
          </p>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {unscheduled.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-cream p-3.5"
              >
                <div className="min-w-0">
                  <Link
                    href={`/studio/${item.id}`}
                    className="block truncate text-sm font-semibold text-ink hover:underline"
                  >
                    {item.title}
                  </Link>
                  <p className="text-xs text-muted">
                    {item.brandName} · {item.format}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="date"
                    value={dateDrafts[item.id] ?? `${month}-15`}
                    onChange={(e) => {
                      const val = e.target.value;
                      setDateDrafts((prev) => ({ ...prev, [item.id]: val }));
                    }}
                    className="h-8 rounded-full border border-border bg-card px-2.5 text-xs text-ink focus:border-ink focus:outline-none"
                  />
                  <button
                    type="button"
                    disabled={scheduleMutation.isPending}
                    onClick={() =>
                      scheduleMutation.mutate({
                        id: item.id,
                        date: dateDrafts[item.id] ?? `${month}-15`,
                      })
                    }
                    className="rounded-full bg-ink px-3 py-1.5 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
                  >
                    Programar
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
