"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { Clapperboard, Loader2, Search, X } from "lucide-react";

import {
  fetchSearchChips,
  formatDuration,
  mediaUrl,
  searchAssets,
  type AssetItem,
} from "@/lib/api";
import { spring } from "@/components/motion/presets";

const MAX_CHIPS_CACHE = 50;
const chipsCache = new Map<string, string[]>();
const chipsInFlight = new Map<string, Promise<string[]>>();

function loadSearchChipsCached(rawQuery: string): Promise<string[]> {
  const key = rawQuery.trim().toLowerCase();
  if (!key) return Promise.resolve([]);
  const cached = chipsCache.get(key);
  if (cached) return Promise.resolve(cached);
  const existing = chipsInFlight.get(key);
  if (existing) return existing;

  const promise = fetchSearchChips(rawQuery.trim())
    .then((res) => {
      if (chipsCache.size >= MAX_CHIPS_CACHE) {
        const oldest = chipsCache.keys().next().value;
        if (oldest !== undefined) chipsCache.delete(oldest);
      }
      chipsCache.set(key, res.chips);
      return res.chips;
    })
    .catch(() => [])
    .finally(() => {
      chipsInFlight.delete(key);
    });

  chipsInFlight.set(key, promise);
  return promise;
}

export function SearchView() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") ?? "";

  const [query, setQuery] = useState(initialQuery);
  const [chips, setChips] = useState<string[]>([]);
  const [results, setResults] = useState<AssetItem[]>([]);
  const [searchMode, setSearchMode] = useState<"hybrid" | "fts+tags">("fts+tags");
  const [timingMs, setTimingMs] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  const runSearch = useCallback(async (q: string, activeChips: string[]) => {
    setLoading(true);
    try {
      const res = await searchAssets({ query: q, chips: activeChips, limit: 24 });
      setResults(res.results);
      setSearchMode(res.searchMode);
      setTimingMs(res.timingMs);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, []);

  // Sección 7.2 paso 4: Los resultados salen primero; las fichas llegan una sola vez y se cachean
  useEffect(() => {
    let active = true;
    const trimmed = initialQuery.trim();

    (async () => {
      try {
        const res = await searchAssets({ query: trimmed, chips: [], limit: 24 });
        if (!active) return;
        setResults(res.results);
        setSearchMode(res.searchMode);
        setTimingMs(res.timingMs);
      } catch {
        if (active) setResults([]);
      } finally {
        if (active) setLoading(false);
      }
    })();

    void loadSearchChipsCached(trimmed).then((resolved) => {
      if (active) setChips(resolved);
    });

    return () => {
      active = false;
    };
  }, [initialQuery]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    const nextUrl = trimmed ? `/search?q=${encodeURIComponent(trimmed)}` : "/search";
    if (trimmed === initialQuery.trim()) {
      void runSearch(trimmed, []);
      if (trimmed) {
        void loadSearchChipsCached(trimmed).then(setChips);
      } else {
        setChips([]);
      }
      return;
    }
    setChips([]);
    router.replace(nextUrl);
  };

  const removeChip = (chipToRemove: string) => {
    const next = chips.filter((c) => c !== chipToRemove);
    setChips(next);
    void runSearch(query, next);
  };

  const hero = results[0];
  const rest = results.slice(1);

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <h1 className="text-3xl font-bold tracking-tight text-ink">Buscar</h1>
        <div className="flex items-center gap-2 text-xs text-muted">
          <span className="rounded-full border border-border bg-card px-3 py-1 font-medium text-ink/80">
            {searchMode === "hybrid"
              ? "Búsqueda inteligente"
              : "Texto y etiquetas"}
          </span>
          {timingMs !== null && (
            <span className="font-mono">{timingMs} ms</span>
          )}
        </div>
      </header>

      <form
        onSubmit={handleSubmit}
        className="flex items-center gap-3 rounded-2xl border border-border bg-card px-4 py-3 shadow-[0_1px_0_rgba(43,39,35,0.03)] focus-within:border-ink"
      >
        <Search className="size-4 shrink-0 text-muted" />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="escribiendo en mi portátil al atardecer"
          className="flex-1 bg-transparent text-base text-ink placeholder:text-muted focus:outline-none"
        />
        {query && (
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setChips([]);
              router.replace("/search");
              void runSearch("", []);
            }}
            aria-label="Limpiar búsqueda"
            className="grid size-7 place-items-center rounded-full text-muted hover:bg-surface hover:text-ink"
          >
            <X className="size-4" />
          </button>
        )}
      </form>

      {/* B11: Fichas llegando con AnimatePresence + contador */}
      <div className="flex min-h-8 flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {chips.length > 0 && (
            <span className="text-sm font-medium text-muted">Buscando:</span>
          )}
          <AnimatePresence>
            {chips.map((chip) => (
              <motion.button
                key={chip}
                type="button"
                layout
                initial={{ opacity: 0, scale: 0.78, y: -4 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.75 }}
                transition={spring}
                onClick={() => removeChip(chip)}
                className="inline-flex items-center gap-1.5 rounded-full bg-pink px-3.5 py-1 text-sm font-medium text-ink transition-colors hover:bg-pink-strong/70"
              >
                {chip}
                <X className="size-3.5 opacity-70" />
              </motion.button>
            ))}
          </AnimatePresence>
        </div>

        <p className="text-sm text-muted">
          {loading ? (
            <span className="inline-flex items-center gap-1.5">
              <Loader2 className="size-3.5 animate-spin" /> Buscando…
            </span>
          ) : (
            `${results.length} ${results.length === 1 ? "toma encontrada" : "tomas encontradas"}`
          )}
        </p>
      </div>

      {/* Rejilla asimétrica fiel a la maqueta Buscar (B11: layout 400ms) */}
      {results.length === 0 && !loading ? (
        <div className="flex min-h-[300px] flex-col items-center justify-center rounded-panel border border-dashed border-border bg-card p-8 text-center">
          <Clapperboard className="size-8 text-muted/60" />
          <p className="mt-3 text-base font-semibold text-ink">
            No encontramos tomas con esa descripción
          </p>
          <p className="mt-1 text-sm text-muted">
            Prueba quitando alguna ficha rosa o buscando por título, formato o etiqueta.
          </p>
        </div>
      ) : hero ? (
        <motion.div
          layout
          transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}
          className="grid gap-5 lg:grid-cols-[1.08fr_1fr]"
        >
          {/* Resultado 01 grande */}
          <motion.div layout transition={{ duration: 0.4 }}>
            <Link
              href={`/library/${hero.id}`}
              className="group flex h-full flex-col overflow-hidden rounded-panel border-2 border-ink bg-card shadow-sm"
            >
              <motion.div
                layoutId={`asset-media-${hero.id}`}
                className="relative aspect-[4/3] w-full flex-1 overflow-hidden bg-surface"
              >
                {hero.thumbUrl ? (
                  <img
                    src={mediaUrl(hero.thumbUrl) ?? undefined}
                    alt={hero.title}
                    className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                  />
                ) : (
                  <div className="grid h-full w-full place-items-center text-muted">
                    <Clapperboard className="size-8 opacity-40" />
                  </div>
                )}
                <span className="absolute bottom-3 left-3 rounded-full bg-ink/85 px-2.5 py-0.5 font-mono text-xs font-medium text-cream">
                  {formatDuration(hero.duration)}
                </span>
              </motion.div>

              <div className="space-y-2.5 p-4">
                <h2 className="text-base font-bold text-ink">
                  01. {hero.title}
                </h2>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <span className="font-mono">{formatDuration(hero.duration)}</span>
                    {hero.tags.slice(0, 2).map((t, i) => (
                      <span
                        key={`${t.category}-${t.name}`}
                        className={`rounded-full px-2.5 py-0.5 font-medium text-ink ${
                          i === 0 ? "bg-pink/70" : "bg-lavender/50"
                        }`}
                      >
                        {t.name}
                      </span>
                    ))}
                  </div>
                  <span className="rounded-full bg-lime px-3 py-0.5 text-xs font-semibold text-ink">
                    {hero.usedCount > 0 ? `Usado en ${hero.usedCount}` : "Sin usar"}
                  </span>
                </div>
              </div>
            </Link>
          </motion.div>

          {/* Resultados 02+ */}
          <div className="grid auto-rows-max gap-4 sm:grid-cols-2">
            {rest.map((clip, idx) => (
              <motion.div
                key={clip.id}
                layout
                transition={{ duration: 0.4 }}
              >
                <Link
                  href={`/library/${clip.id}`}
                  className="group block overflow-hidden rounded-card border border-border bg-card transition-colors hover:border-ink"
                >
                  <motion.div
                    layoutId={`asset-media-${clip.id}`}
                    className="relative aspect-[16/10] w-full overflow-hidden bg-surface"
                  >
                    {clip.thumbUrl ? (
                      <img
                        src={mediaUrl(clip.thumbUrl) ?? undefined}
                        alt={clip.title}
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                      />
                    ) : (
                      <div className="grid h-full w-full place-items-center text-muted">
                        <Clapperboard className="size-5 opacity-40" />
                      </div>
                    )}
                  </motion.div>
                  <div className="p-3">
                    <p className="truncate text-sm font-semibold text-ink">
                      {String(idx + 2).padStart(2, "0")}. {clip.title}
                    </p>
                    <p className="mt-0.5 text-xs text-muted">
                      {formatDuration(clip.duration)} ·{" "}
                      {clip.usedCount > 0 ? `Usado en ${clip.usedCount}` : "Sin usar"}
                    </p>
                  </div>
                </Link>
              </motion.div>
            ))}
          </div>
        </motion.div>
      ) : null}
    </div>
  );
}
