"use client";

import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { Film, Layers, Play, Sparkles } from "lucide-react";

const WORD_MI = Array.from("Mi");
const WORD_ESTUDIO = Array.from("Estudio");

const INTRO_DURATION_MS = 2750;
const REDUCED_DURATION_MS = 700;

const EASE_OUT_EXPO = [0.16, 1, 0.3, 1] as const;
const EASE_IN_OUT_QUINT = [0.83, 0, 0.17, 1] as const;

const SPARKLES = [
  { x: -116, y: -62, size: 10, color: "#dfe600", delay: 0.56 },
  { x: 112, y: -56, size: 12, color: "#e793cc", delay: 0.62 },
  { x: -94, y: 58, size: 8, color: "#ad99d5", delay: 0.66 },
  { x: 98, y: 52, size: 9, color: "#dfe600", delay: 0.7 },
  { x: 0, y: -96, size: 7, color: "#e793cc", delay: 0.64 },
] as const;

const PILLARS = [
  { label: "Video", icon: Film, tone: "bg-pink/85 text-ink", delay: 1.05 },
  { label: "Biblioteca", icon: Layers, tone: "bg-lavender/85 text-ink", delay: 1.15 },
  { label: "Carruseles", icon: Sparkles, tone: "bg-lime text-ink", delay: 1.25 },
] as const;

function IntroSequence({
  onSkip,
  reduced,
}: {
  onSkip: () => void;
  reduced: boolean;
}) {
  return (
    <motion.div
      role="dialog"
      aria-modal="true"
      aria-label="Presentación de MiEstudio"
      initial={reduced ? { opacity: 0 } : { opacity: 1, clipPath: "inset(0% 0% 0% 0%)" }}
      animate={
        reduced
          ? { opacity: [0, 1, 1, 0] }
          : {
              opacity: 1,
              clipPath: [
                "inset(0% 0% 0% 0%)",
                "inset(0% 0% 0% 0%)",
                "inset(0% 0% 100% 0%)",
              ],
            }
      }
      transition={
        reduced
          ? { duration: 0.68, times: [0, 0.25, 0.75, 1] }
          : { duration: 2.72, times: [0, 0.8, 1], ease: EASE_IN_OUT_QUINT }
      }
      exit={{ opacity: 0, transition: { duration: 0.2, ease: "easeOut" } }}
      className="fixed inset-0 z-[100] flex items-center justify-center overflow-hidden bg-cream select-none"
    >
      {/* Malla ambiental suave (sin círculos planos duros) */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage:
            "radial-gradient(rgba(43,39,35,0.08) 1px, transparent 1px)",
          backgroundSize: "30px 30px",
        }}
      />

      {!reduced && (
        <>
          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0, scale: 0.75, x: -40, y: -30 }}
            animate={{ opacity: 0.62, scale: 1.08, x: 0, y: 0 }}
            transition={{ duration: 1.5, ease: EASE_OUT_EXPO }}
            className="pointer-events-none absolute -top-28 left-[6%] h-[420px] w-[420px] rounded-full bg-lavender/65 blur-3xl"
          />
          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0, scale: 0.72, x: 40, y: 30 }}
            animate={{ opacity: 0.65, scale: 1.06, x: 0, y: 0 }}
            transition={{ duration: 1.55, delay: 0.08, ease: EASE_OUT_EXPO }}
            className="pointer-events-none absolute right-[5%] -bottom-32 h-[460px] w-[460px] rounded-full bg-lime/70 blur-3xl"
          />
          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0, scale: 0.7 }}
            animate={{ opacity: 0.58, scale: 1.05 }}
            transition={{ duration: 1.35, delay: 0.14, ease: EASE_OUT_EXPO }}
            className="pointer-events-none absolute top-[18%] right-[16%] h-[300px] w-[300px] rounded-full bg-pink/80 blur-3xl"
          />

          {/* Tarjetas editoriales flotando en profundidad (izquierda y derecha) */}
          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0, x: -90, y: 30, rotate: -18, scale: 0.85 }}
            animate={{
              opacity: [0, 0.92, 0.92, 0],
              x: [-90, 0, 10, -24],
              y: [30, 0, -10, -34],
              rotate: [-18, -11, -9, -15],
              scale: [0.85, 1, 1, 0.92],
            }}
            transition={{ duration: 2.3, delay: 0.36, times: [0, 0.25, 0.78, 1], ease: EASE_OUT_EXPO }}
            className="pointer-events-none absolute left-[10%] top-[28%] hidden h-44 w-32 flex-col justify-between rounded-3xl border border-ink/12 bg-pink/85 p-3.5 shadow-[0_24px_60px_-20px_rgba(43,39,35,0.22)] backdrop-blur-sm lg:flex"
          >
            <div className="flex h-20 items-center justify-center rounded-2xl bg-cream/75">
              <Play className="size-6 fill-ink text-ink" />
            </div>
            <div className="space-y-1.5">
              <div className="h-2 w-full rounded-full bg-ink/15" />
              <div className="h-2 w-2/3 rounded-full bg-ink/10" />
            </div>
          </motion.div>

          <motion.div
            aria-hidden="true"
            initial={{ opacity: 0, x: 90, y: 24, rotate: 18, scale: 0.85 }}
            animate={{
              opacity: [0, 0.92, 0.92, 0],
              x: [90, 0, -10, 24],
              y: [24, 0, -12, -32],
              rotate: [18, 10, 8, 14],
              scale: [0.85, 1, 1, 0.92],
            }}
            transition={{ duration: 2.3, delay: 0.44, times: [0, 0.25, 0.78, 1], ease: EASE_OUT_EXPO }}
            className="pointer-events-none absolute right-[10%] bottom-[24%] hidden h-36 w-36 flex-col justify-between rounded-3xl border border-ink/12 bg-lime p-3.5 shadow-[0_24px_60px_-20px_rgba(43,39,35,0.2)] lg:flex"
          >
            <span className="inline-flex w-fit rounded-full bg-ink px-2.5 py-0.5 font-mono text-[10px] font-bold text-cream">
              1:1
            </span>
            <div className="grid grid-cols-3 gap-1.5">
              <span className="h-12 rounded-xl bg-cream/85" />
              <span className="h-12 rounded-xl bg-pink/90" />
              <span className="h-12 rounded-xl bg-lavender/90" />
            </div>
          </motion.div>
        </>
      )}

      {/* Composición central cinematográfica */}
      <motion.div
        animate={
          reduced
            ? undefined
            : {
                y: [0, 0, -28],
                scale: [1, 1, 0.96],
              }
        }
        transition={
          reduced
            ? undefined
            : { duration: 2.72, times: [0, 0.76, 1], ease: EASE_IN_OUT_QUINT }
        }
        className="relative z-10 flex flex-col items-center justify-center px-6 text-center"
      >
        {/* Emblema + ondas + destellos */}
        <div className="relative flex h-32 w-48 items-center justify-center sm:h-36">
          {!reduced && (
            <>
              <motion.span
                aria-hidden="true"
                initial={{ scale: 0.35, opacity: 0 }}
                animate={{ scale: [0.35, 2.3], opacity: [0.7, 0] }}
                transition={{ delay: 0.42, duration: 0.85, ease: "easeOut" }}
                className="pointer-events-none absolute size-20 rounded-full border-2 border-pink-strong"
              />
              <motion.span
                aria-hidden="true"
                initial={{ scale: 0.35, opacity: 0 }}
                animate={{ scale: [0.35, 2.9], opacity: [0.45, 0] }}
                transition={{ delay: 0.52, duration: 1.0, ease: "easeOut" }}
                className="pointer-events-none absolute size-20 rounded-full border border-ink/30"
              />

              {SPARKLES.map((sp, i) => (
                <motion.span
                  key={i}
                  aria-hidden="true"
                  initial={{ x: 0, y: 0, scale: 0, opacity: 0, rotate: 0 }}
                  animate={{
                    x: sp.x,
                    y: sp.y,
                    scale: [0, 1.2, 0],
                    opacity: [0, 1, 0],
                    rotate: 90,
                  }}
                  transition={{
                    delay: sp.delay,
                    duration: 0.78,
                    ease: EASE_OUT_EXPO,
                  }}
                  style={{
                    width: sp.size,
                    height: sp.size,
                    backgroundColor: sp.color,
                  }}
                  className="pointer-events-none absolute rounded-[3px] shadow-xs"
                />
              ))}
            </>
          )}

          {/* Contenedor vítreo del emblema */}
          <motion.div
            initial={reduced ? { opacity: 0, scale: 0.94 } : { scale: 0.55, opacity: 0, rotate: -14 }}
            animate={
              reduced
                ? { opacity: 1, scale: 1 }
                : { scale: [0.55, 1.08, 1], opacity: 1, rotate: 0 }
            }
            transition={{
              delay: reduced ? 0 : 0.14,
              duration: reduced ? 0.2 : 0.72,
              ease: EASE_OUT_EXPO,
            }}
            className="relative grid size-28 place-items-center rounded-[2.25rem] border border-white/80 bg-cream/90 shadow-[0_24px_60px_-18px_rgba(43,39,35,0.28)] backdrop-blur-md sm:size-32"
          >
            <svg
              width="86"
              height="86"
              viewBox="0 0 36 36"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
              className="overflow-visible sm:h-24 sm:w-24"
            >
              <motion.g
                style={{ transformBox: "view-box", transformOrigin: "18px 18px" }}
                initial={reduced ? false : { x: -18, y: 12, rotate: -32, opacity: 0, scale: 0.7 }}
                animate={{ x: 0, y: 0, rotate: 0, opacity: 1, scale: 1 }}
                transition={{ delay: 0.18, type: "spring", stiffness: 310, damping: 18 }}
              >
                <rect x="3" y="10" width="30" height="11" rx="5.5" transform="rotate(-38 18 18)" fill="#ad99d5" />
                <rect x="3" y="10" width="17" height="11" rx="5.5" transform="rotate(-38 18 18)" fill="#f2c1ea" />
              </motion.g>

              <motion.g
                style={{ transformBox: "view-box", transformOrigin: "18px 18px" }}
                initial={reduced ? false : { x: 18, y: -12, rotate: 32, opacity: 0, scale: 0.7 }}
                animate={{ x: 0, y: 0, rotate: 0, opacity: 1, scale: 1 }}
                transition={{ delay: 0.28, type: "spring", stiffness: 310, damping: 18 }}
              >
                <rect x="3" y="15" width="30" height="11" rx="5.5" transform="rotate(38 18 18)" fill="#dfe600" />
              </motion.g>

              <motion.circle
                cx="18"
                cy="18"
                r="5.2"
                fill="#e793cc"
                style={{ transformBox: "view-box", transformOrigin: "18px 18px" }}
                initial={reduced ? false : { scale: 0, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ delay: 0.44, type: "spring", stiffness: 520, damping: 16 }}
              />
            </svg>
          </motion.div>
        </div>

        {/* Wordmark gigante con pincelada lima fluida */}
        <h1
          aria-label="MiEstudio"
          className="mt-5 flex items-baseline justify-center text-[clamp(3.4rem,10.5vw,6.8rem)] leading-none font-bold tracking-[-0.048em] text-ink"
        >
          <span className="flex overflow-hidden py-1.5 pr-0.5">
            {WORD_MI.map((char, i) => (
              <motion.span
                key={`mi-${i}`}
                initial={reduced ? false : { y: "115%", rotate: 8, opacity: 0 }}
                animate={{ y: "0%", rotate: 0, opacity: 1 }}
                transition={{
                  delay: reduced ? 0 : 0.48 + i * 0.05,
                  type: "spring",
                  stiffness: 380,
                  damping: 22,
                }}
                className="inline-block origin-bottom-left"
              >
                {char}
              </motion.span>
            ))}
          </span>

          <span className="relative isolate inline-flex overflow-hidden py-1.5">
            {!reduced && (
              <motion.span
                aria-hidden="true"
                initial={{ scaleX: 0 }}
                animate={{ scaleX: 1 }}
                transition={{ delay: 0.9, duration: 0.5, ease: EASE_OUT_EXPO }}
                className="pointer-events-none absolute right-0 bottom-2.5 left-0 z-0 h-[0.2em] origin-left rounded-full bg-lime"
              />
            )}
            {WORD_ESTUDIO.map((char, i) => (
              <motion.span
                key={`es-${i}`}
                initial={reduced ? false : { y: "115%", rotate: 8, opacity: 0 }}
                animate={{ y: "0%", rotate: 0, opacity: 1 }}
                transition={{
                  delay: reduced ? 0 : 0.58 + i * 0.038,
                  type: "spring",
                  stiffness: 380,
                  damping: 22,
                }}
                className="relative z-10 inline-block origin-bottom-left"
              >
                {char}
              </motion.span>
            ))}
          </span>
        </h1>

        {/* 3 píldoras animadas */}
        <div className="mt-5 flex flex-wrap items-center justify-center gap-2.5">
          {PILLARS.map(({ label, icon: Icon, tone, delay }) => (
            <motion.span
              key={label}
              initial={reduced ? false : { opacity: 0, y: 14, scale: 0.85 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{
                delay: reduced ? 0 : delay,
                type: "spring",
                stiffness: 420,
                damping: 22,
              }}
              className={`inline-flex items-center gap-1.5 rounded-full border border-ink/10 px-4 py-1.5 text-xs font-semibold shadow-xs ${tone}`}
            >
              <Icon className="size-3.5" strokeWidth={2.2} />
              {label}
            </motion.span>
          ))}
        </div>

        {/* Barra de carga degradada minimalista */}
        <div className="mt-8 h-1.5 w-60 overflow-hidden rounded-full bg-ink/10 sm:w-72">
          <motion.div
            initial={{ scaleX: 0 }}
            animate={{ scaleX: 1 }}
            transition={{
              duration: reduced ? 0.5 : 2.15,
              delay: reduced ? 0 : 0.12,
              ease: [0.32, 0, 0.16, 1],
            }}
            className="h-full origin-left rounded-full bg-gradient-to-r from-pink-strong via-lavender to-lime"
          />
        </div>
      </motion.div>

      {/* Botón Saltar centrado (no choca con indicadores de esquina) */}
      <motion.button
        type="button"
        onClick={onSkip}
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: reduced ? 0 : 0.35, duration: 0.25 }}
        className="fixed bottom-6 left-1/2 z-40 inline-flex -translate-x-1/2 items-center gap-2 rounded-full border border-ink/15 bg-cream/90 px-4 py-2 text-xs font-semibold text-ink shadow-sm backdrop-blur-sm transition-transform hover:scale-[1.04] hover:bg-cream focus:outline-none focus-visible:ring-2 focus-visible:ring-ink"
      >
        Saltar
        <kbd className="rounded bg-surface px-1.5 py-0.5 font-mono text-[10px] text-muted">
          Esc
        </kbd>
      </motion.button>
    </motion.div>
  );
}

/**
 * Se reproduce SIEMPRE al cargar o recargar la página (no persiste en sessionStorage).
 * Al navegar entre secciones dentro de la app, AppShell permanece montado y no la repite.
 */
export function IntroSplash() {
  const prefersReduced = useReducedMotion() ?? false;
  const [visible, setVisible] = useState(true);

  const dismiss = useCallback(() => {
    setVisible(false);
  }, []);

  useEffect(() => {
    if (!visible) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const timer = window.setTimeout(
      dismiss,
      prefersReduced ? REDUCED_DURATION_MS : INTRO_DURATION_MS,
    );

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        dismiss();
      }
    };
    window.addEventListener("keydown", onKeyDown);

    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [visible, prefersReduced, dismiss]);

  return (
    <AnimatePresence>
      {visible && <IntroSequence onSkip={dismiss} reduced={prefersReduced} />}
    </AnimatePresence>
  );
}
